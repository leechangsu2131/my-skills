---
name: personal-daily-intake
description: 그날 있었던 일을 제미나이(스킬)에 쭉 말해 받은 정리본(md)을 갈래별로 나눠 저장한다 — 할 일·일정은 일정DB 시트(카톡 아침 알림), 읽은 책은 Notion 독서 DB, 수업 후기·생각은 옵시디언 노트, 전체 원문은 볼트 daily/날짜.md. '하루 기록 저장해줘', '오늘 기록 넣어줘', '제미나이 정리본 저장', '하루 정리 넣어줘', '일일 기록' 같은 요청에 쓴다.
metadata:
  category: 개인·생활
  status: 개발
  version: v0.4.0
  summary: 제미나이 스킬이 받아쓰고 나눈 하루 기록 md를 일정DB 시트·Notion 독서 DB·옵시디언(daily/, 00_Inbox, 10_NOTE/수업)에 표로 확인받고 한 번에 나눠 넣는다. 같은 것을 두 번 넣지 않는다.
---

# personal-daily-intake — 하루 기록 나눠 넣기

말하기와 받아쓰기는 제미나이가, 저장은 이 스킬이 맡는다. 다시 찾는 곳은 옵시디언 볼트 하나로 모으고,
Notion·시트에는 처리할 것(할 일, 책 행)만 보낸다. mem 대신 볼트 `daily/`가 원시 기록 층이다
(볼트 운용지침 v15 보완 2026-11-27).

## 흐름
1. 제미나이에서 [gem_prompt.md](gem_prompt.md)의 지침으로 만든 제미나이 스킬에 하루 일을 쭉 말한다 → md 한 장을 받는다.
2. 그 대화 화면에서 즐겨찾기 **'제미나이 내보내기'**(북마클릿)를 누른다 → 다운로드 폴더에 `하루기록-YYYY-MM-DD.md`(정리본)와
   `gemini-날짜-제목.json`(내가 쓴 말·답 전부)이 생긴다. `plan`·`apply` 가 다운로드 폴더에서 집어 inbox·대화 보관 폴더(`gemini\`)로 옮긴다.
   북마클릿 만들기: `python intake.py bookmarklet` → 클립보드의 주소를 Chrome 즐겨찾기 URL 칸에 붙여 넣기(한 번만).
   다운로드 대신 중앙 `.env` 의 `PERSONAL_DAILY_INTAKE__DROP` 폴더(예: 구글 드라이브 `my-skills-개인자료\노트`)에 둬도 된다 — 거기 것은 원본을 두고 복사만.
   **정리본 없이 그냥 나눈 대화**(하루 기록 스킬 전에 한 대화 등)는 `python intake.py convert` — 그 json 에서 내가 한 말만 모아
   Gemini CLI 에 같은 지침으로 다시 정리시켜 inbox 에 md 로 둔다(날짜를 모르면 '확인 필요'에 '날짜 확인').
   북마클릿 없이: md 를 복사해 `내 문서\my-skills-data\personal-daily-intake\inbox\YYYY-MM-DD.md`로 저장해도 된다.
3. Claude에게 "하루 기록 저장해줘" → Claude가 `plan`으로 표를 보여 준다 → 교사가 동의하면 `route`(볼트 몫은 옵시디언 작업자에게) 또는 `apply`(볼트까지 이 PC 에서 직접).
   **녹음 하루 기록**(`personal-knowledge-inbox` 가 받아씀)은 표 없이 곧바로 `route` 가 돈다(교사 결정 2026-12-22).

4. **제미나이에 그냥 떠들어 둔 것**(정리해 달라는 말·북마클릿 없이)은 `python intake.py gemini` — 선생님 Chrome 창을 맨 뒤에 조용히 열어 새로 한 말만 읽고,
   기술 질문·시킨 일은 빼고, 하루 기록 md 한 장 → `route` 까지. 교사 PC 는 매일 12:40·16:20 자동(`intake.py schedule`, 손을 20초 뗐을 때 시작·30분까지 기다림, 기록 `log.txt`).
   읽은 말은 그 PC 의 `gemini_state.json` 에만 적히니 **예약은 한 PC 에만**. 교사 결정 2026-12-24 "그런 것들도 알아서 노트가 되면 좋겠구먼".
5. **수업 반성도 함께**: `route <md> --lesson <전사본.txt> --note "선생님이 알려 준 사실"` — 작업자가 전사 시각을 근거로 `10_NOTE/수업` 후기 노트를 쓴다(전사본은 볼트에 안 넣음). 자동은 아님.

## 언제 쓰나
- 제미나이 하루 기록 정리본을 저장할 때
- 쓰지 않음: 수업 중 메모·녹음(→ `teacherlesson-assistant`), 학생 기록 일괄 정리(→ `classmanage-student-classifier`),
  볼트 전체 재분류(→ `personal-obsidansystem-main`)

## 준비
- `pip install -r requirements.txt` (requests, gspread, google-auth)
- 중앙 `.env`: `DB_SHEET_ID`·`GOOGLE_SERVICE_ACCOUNT_FILE`(school-todo-kakao 와 같은 값), `NOTION_TOKEN`,
  `PERSONAL_DAILY_INTAKE__NOTION_READING_DB_ID`(독서 DB), 볼트 경로 `PERSONAL_OBSIDANSYSTEM_MAIN__VAULT`
  (이 스킬만 다른 볼트를 쓰려면 `PERSONAL_DAILY_INTAKE__VAULT`)
- **Notion 연결**: `NOTION_TOKEN` 의 연결 이름은 **`book manage`** 다(2026-11-28 확인). 이 연결에 공유된 DB 만 읽고 쓸 수 있다 —
  지금은 독서 DB 뿐. 업무일지·습관 DB 를 쓰려면 Notion 에서 그 DB(또는 DB 가 든 페이지)를 열고
  오른쪽 위 ··· → 연결 → `book manage` 추가. 확인은 `python intake.py notion`(무엇이 보이고 무엇이 안 보이는지 + 연결 방법).
  업무일지·습관기록·프로젝트 DB 는 2026-11-28 공유·연결됨(DB id: `.env` `PERSONAL_DAILY_INTAKE__NOTION_WORK|HABIT|PROJECT_DB_ID`).

## 사용법
```powershell
python intake.py plan            # inbox 의 가장 최근 md → 표만 (아무것도 안 바꿈)
python intake.py apply           # 표대로 넣기
python intake.py apply 파일.md --skip notion   # 인터넷·권한 문제로 한쪽을 빼고
python intake.py gemini          # 제미나이에 말해 둔 새 대화 → 하루 기록 → route (자동 예약: schedule --time 16:20)
python intake.py route [파일]   # 시트·Notion·아이디어는 바로, 볼트 몫은 옵시디언 작업자에게 새 대화로(util-worker-foreman pick→drafts→send)
```

## 갈래 → 보낼 곳
| 갈래 | 보낼 곳 |
|---|---|
| 할일 | 일정DB 시트, 구분 `개인`, 날짜=기한 (카톡 아침 알림 `D-n`) |
| 일정 | 일정DB 시트, 구분 `학교`/`출장` |
| 수업 · 후기 | 새 노트 `10_NOTE/수업/<제목>.md` (`type: 후기`, `engine: experiment`) |
| 수업 · 다음 아이디어 | 새 노트 `00_Inbox/<제목>.md` (`type: idea`) |
| 수업 · 요령 | 후보만 — 과목 노트(`수학.md` 등) '진행 방식'에 덧붙이기는 교사 확인 뒤 |
| 생각 | 새 노트 `00_Inbox/<제목>.md` (`type: 단상`, domain 은 제미나이가 준 값) |
| 독서 | Notion 독서 DB 새 행(책제목·한줄평·읽은기간) |
| 학생 | Edge C 의 '초등3학년 대상 학생 관리' 프로젝트에 새 대화로 → 그 창이 Supabase `class-manage` 에 기록(학생 이야기가 나온 문단만 보냄, 교사 결정 2026-12-24). 못 보내면 `class_todo/` 에 남아 다음 실행 때 다시 |
| 투자 | 후보만 — 투자시트 분위기 일지(`personal-invest-sheet`) |
| 업무 | Notion 업무일지 새 행(이름·날짜, 말에 프로젝트 이름이 나오면 프로젝트 DB 에 연결, 본문에 내용·daily 링크) |
| 일기 | 볼트 daily 에만. 감정은 그날 파일 속성 `감정: [😤]`, 민감한 내용이 있으면 `민감: true` |
| 습관 | Notion 습관기록 — 그날 줄이 있으면 해당 칸(운동·독서·명상·물·일찍자기·감사일기)만 체크, 없으면 새 줄 |
| 개선 | 데이터 폴더 `ideas.json` 에 적음(대상 스킬을 낱말로 짐작) → `python intake.py ideas` 로 보고, 교사가 고른 것을 그 스킬 `ISSUES.md` 📌 백로그로 옮김 → S8 로 작업자에게 감 |
| 모든 조각 | 볼트 `daily/YYYY-MM-DD.md` (원문 그대로 + '보낸 곳' 목록) |

**Notion 은 2026-12-31 까지만**(교사 결정 2026-12-22 "올해까지는 노션 업무일지에 넣자") — 그 뒤 업무·습관 조각은 볼트 daily 에만(`NOTION_UNTIL`). **독서 DB 는 계속**(같은 날 "노션 독서db는 계속 쓸것 같다").

**route — 볼트 몫은 옵시디언 작업자**(교사 결정 2026-12-22 "옵시디언 관리하는 크롬에게 맡겨서 넣는게 맞지 싶다"): 볼트 밖(시트·Notion·아이디어)은 이 PC 에서 바로 넣고, 볼트 몫(daily·새 노트·흡수 후보)은 `foreman.py pick … --group 옵시디언` 이 추천한 작업자에게 정리본을 붙여 새 대화로 맡긴다(글: 데이터 폴더 `handoff/<날짜>.txt`). 현황판이 없거나 빈 작업자가 없으면 예전처럼 볼트에 직접 쓴다.

**못 넣은 것**(route·gemini): 시트·Notion 에 못 넣은 조각은 데이터 폴더 `route_todo\` 에 남아 다음 실행 때 다시 들어간다. 날짜가 틀렸으면 그 파일을 고치고, 안 넣을 것이면 파일을 지운다.

## Claude 행동 지침
- 먼저 `plan` 표를 보여 주고 교사가 동의한 뒤에만 `apply`. 표를 고치고 싶다고 하면 inbox 의 md 를 고친 뒤 다시 `plan`.
- 원문은 고치지 않는다. 기존 노트는 고치지 않는다(새 파일만 만든다). 후보는 교사가 고르면 그때 손으로 반영한다.
- 공명은 교사가 직접 한 말만 — 제미나이가 `공명: 없음`이면 비워 둔다.
- 민감 조각(학생 이름·가족·건강·남의 사적인 일)은 화면 표에 제목을 내지 않는다. 볼트에는 넣되 `민감: true`를 단다.
- **개선 아이디어 옮기기**: apply 뒤 `python intake.py ideas` 표를 보여 주고, 교사가 고른 번호를 그 스킬 `ISSUES.md` 📌 백로그 맨 위에 `### ISSUE-<다음 번호>: <제목> (날짜)` + `- **상태**: 📌 백로그 — 교사 아이디어(하루 기록 <날짜>)` + 내용으로 적는다. my-skills 는 공개 저장소라 학생 이름·사적인 내용은 빼고 기능만 쓴다. 대상이 `HomePage`·`invest-sheet(GitLab)`이면 그 저장소의 ISSUES 에, `(대상 확인 필요)`면 교사에게 묻는다. 옮긴 뒤 `python intake.py ideas --done <번호들>`.
- 볼트 파일은 직접 커밋하지 않는다. 이창수의 Obsidian Git 자동 백업이 올린다(볼트 작업자 가이드).

## 고칠 때
- `send_vault_job` 에서 `pythonw`로 부르는 작업자 프로세스에도 `CREATE_NO_WINDOW` 를 준다. 예약된 지식 모으기가 작업자 전달을 거칠 수 있다 (→ ISSUE-014).
- 볼트 파일의 앞머리는 옵시디언에서 고쳐졌을 수 있다(여러 줄 목록, `false`). 속성을 덧쓸 때 그 모양도 읽고 있던 값은 남긴다 (→ ISSUE-013).
- `route` 는 볼트 몫을 맡긴 md 를 늘 `done` 으로 옮긴다(inbox 에 두면 두 번 맡김). 볼트 밖 실패는 `route_todo/` 로 남긴다 — 새 쓰기를 붙일 때는 다시 넣어도 두 번 안 들어가게 만든다 (→ ISSUE-015).
- daily 는 두 길로 쓴다: `write_daily`(직접)와 `HANDOFF`(옵시디언 작업자). 앞머리 속성을 바꾸면 둘 다 고친다 (→ ISSUE-012).
- 작업자에게 보내는 글은 `HANDOFF`·`handoff_text`. 새 대화 '까닭'(`--why`)에 '선생님 결정·판단'이 있으면 foreman 이 막는다("선생님 결정은 그 질문이 나온 대화로", util-worker-foreman ISSUE-034) → 까닭은 '총괄이 맡김 — …' (→ ISSUE-009).
- `route` 로그 '작업자에게 못 맡김(…) — 볼트에 직접 씀' 은 그 PC 에 크롬 프로필 매니저 현황판이 없을 때(밤 9시 다른 PC 등) 정상 (→ ISSUE-009).

- `gemini` 의 화면 읽기는 `gemini_chats.py`: 창은 제목에 'Gemini' 가 보여야 우리 것으로 잡고(선생님이 새로 연 창을 닫지 않게), 막 뜬 제목 없는 창은 '쓰던 창'으로 기억하지 않는다 — 기억하면 되돌릴 때마다 우리 창이 앞으로 온다. `quiet_view.read` 는 창이 접혀 있으면 바로 None 이라 `_wait` 로 다시 읽는다. 대화 날짜는 화면에 없다(내 활동 페이지도 빈 화면) → 돌린 날 (→ ISSUE-010). 못 읽은 대화는 상태 파일 `_retry` 에 남겨 다음에 찾아 읽는다 (→ ISSUE-016).
- AI 가 옮긴 '원문'은 글자가 바뀐다 → `convert` 가 내가 한 말로 바꿔 넣는다. 말한 것 고르기도 AI 답만 믿지 않고 `spoken`(한글 비율)으로 한 번 더 (→ ISSUE-010).
- Gemini CLI 는 하루 한도가 차면 뜻 모를 코드로 멈춘다(까닭은 `%TEMP%\gemini-client-error-*.json`) → `gemini_answer` 가 제미나이 웹 전용 크롬으로 넘긴다 (→ ISSUE-011).
- `route` 를 시험에서 부를 때는 `classroom=` 을 꼭 가짜로 준다 — 안 주면 실제 창에 학생 기록이 간다 (→ ISSUE-011).
- 작업자에게 `send` 의 ⏳ 는 매니저가 들고 있는 것이라 맡긴 것으로 본다. 실패로 보면 볼트에 두 벌. 첨부는 나중에 붙으니 `handoff/` 에 복사한 것을 준다 (→ ISSUE-010).
- 고친 뒤 실제로 돌려 볼 때는 `gemini` 를 바로 돌리지 말고 `QuietGemini`·`fresh_chats`·`pick_talks` 까지만 — 뒤는 시트·Notion·볼트에 실제로 넣는다.

## 문서
- [gemini_chats.py](gemini_chats.py) — 제미나이 최근 대화를 조용히 읽는 부분
- [gemini_bookmarklet.js](gemini_bookmarklet.js) — 제미나이 대화 내보내기 북마클릿 원본(`python intake.py bookmarklet` 이 한 줄로 만듦)
- [gem_prompt.md](gem_prompt.md) — 제미나이 스킬 지침(형식을 바꾸면 `intake.py`도)
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 진행 중인 일
