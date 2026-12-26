---
name: teacherlesson-assistant
description: "수업 비서. Supabase 진도(lesson_* 표)의 그날 수업을 교시별로 넘겨 보며 화면 왼쪽에 수업 흐름·주의점·메모를 띄우고 오른쪽에는 출판사 수업 사이트를 배치한다. 녹음·메모·알림장 초안·진도 조정을 한 화면에서 한다. '내일 수업 준비해줘', '수업 흐름 만들어줘', '오늘 수업 정리해줘', '출판사 지도서 특징 정리', '수업 비서 켜줘', '지도서 받아줘' 같은 요청에 사용한다."
metadata:
  category: 수업·교사 도구
  status: 개발
  version: v0.1.0
  summary: 진도표·지도서·출판사 사이트·녹음·메모를 묶은 교시별 수업 진행 화면과, 수업 뒤 메모를 정리해 다음 수업에 반영하는 Claude 작업 절차.
---

# 수업 비서 (teacherlesson-assistant)

수업 비서는 그날 수업을 교시별로 넘겨 보면서, 수업 흐름·주의점·메모를 한 화면에 보여 주는 도구다. 날마다 쓰는 기능은 스크립트가 알아서 하고, Claude는 자동화·연결·검토만 맡는다.

- **수업 화면** (`assistant_server.py` + `web/index.html`)
  - Supabase에서 시간표를 읽는다. 완료·연장·이동, 그리고 오늘 교시의 과목 바꾸기를 Supabase에 저장한다.
  - 화면 배치: 수업 비서는 **기본 화면 전체**에 열고, 수업 사이트는 오른쪽 모니터 전체에 연다. 오른쪽 모니터가 없으면 수업 사이트도 기본 화면 전체에 열린다(`open_window`). 예전의 "왼쪽 1/3"과 `left_ratio` 설정은 지금은 쓰지 않는다.
  - 이 밖의 화면 기능(⛶ 전체 화면 작업공간, 학생 출결 메모, 휴대폰 사진 받기, 라운지, 💬 학생 대응 멘트, 🎙 말로 명령, 🗑 지울 녹음 후보)은 [README.md](README.md)의 "전체 화면 작업공간과 최근 기능"에 있다.
  - `🎯 수업 진행`은 수업 단계·발문·활동·남은 시간만 크게 보여 주는 모드다.
  - 오늘 저장된 녹음은 화면에서 찾아 듣고 저장할 수 있다. **🎧 클로바노트용 MP3 받기**를 누르면 클로바노트에 올릴 수 있는 MP3(64 kbps 모노, 50분에 약 23 MB)를 받는다.
    - 원본 녹음은 그대로 둔다.
    - 소리 도구(ffmpeg)는 켤 때 부품으로 스스로 깔린다(`imageio-ffmpeg`).
    - 클로바노트에 올리는 일은 교사가 직접 한다(녹음에 학생 목소리가 들어 있기 때문이다).
  - **수업 분석** 탭은 학생이 없는 때 교사가 혼자 남긴 복기 음성을 새로 녹음해 해당 차시의 지도서 쪽과 Gemini에 보낸다. 기존 `sessions/` 수업 녹음은 읽거나 보내지 않는다. 전송 전 학생 목소리·이름·개인정보가 없음을 확인하며 녹음·결과는 PC에 저장하지 않는다. 자세한 내용은 [docs/LESSON_ANALYSIS.md](docs/LESSON_ANALYSIS.md).
  - 수업 기록은 차시 ID별로 내 컴퓨터의 데이터 폴더에 저장한다.
  - **📅 일정·할 일 칸**(`schedule_panel.py` + `web/agenda.js`): `school-todo-kakao` 의 일정DB 시트(카톡 아침 알림과 같은 시트)를 10분마다 읽어, 위쪽 한 줄(개수만) → 누르면 오늘 행사·할 일 D-day·이번 주 일정. 쉬는 시간에는 '지금 할 일' 아래에 다음 교시 과목과 오늘까지 할 일 수가 보인다. '빠른 할 일'은 **확인 창을 거친 한 줄만** 시트의 `빠른입력` 탭에 적고, 일정에는 다음 sync 뒤에 나타난다. 🎯 수업 진행 화면에서는 숨긴다. 필요한 것: 중앙 `.env` 의 `school-todo-kakao` 설정(`DB_SHEET_ID`, `GOOGLE_SERVICE_ACCOUNT_FILE` 또는 `…_JSON`, 필요하면 `DB_TAB`·`INBOX_TAB`)과 `python -m pip install gspread`. 없으면 칸을 눌렀을 때 이유가 보이고 다른 기능은 그대로다. 시트가 15초 안에 응답하지 않으면 '아직 응답하지 않아요'가 보이고, 뒤에서 읽기가 끝난 다음 ↻ 새로 읽기를 누르면 나타난다. 시트 설정(서비스 계정 키 포함)은 시트를 여는 동안에만 환경변수에 둔다.
  - **🔄 다시 켜기**: 새 판이 오면 단추가 `🔄 새 판`으로 바뀌고, 60초 동안 손을 안 쓰면 저절로 바뀐 뒤 보던 날짜·교시·쓰던 글로 돌아온다. 녹음·글쓰기·수업 단계·🎯 수업 진행 중에는 저절로 안 바뀐다. 지금 바꾸려면 단추나 양쪽 Shift → `R`.
  - **📣 신고·제안**(`feedback.py` + `web/feedback.js`): 위쪽 📣 단추 또는 **왼쪽 Shift+오른쪽 Shift → `G`**(단축키 묶음, `web/keys.js`). 🐞 문제 신고·💡 제안을 이 PC 데이터 폴더 `feedback/` 에 저장한다(저장소 밖). 보낼 때 PC 화면 사진도 넣는다. 읽는 법은 아래 G.
  - Supabase에 연결하려면 중앙 `.env`에 `SUPABASE_URL`(또는 `NEXT_PUBLIC_SUPABASE_URL`)과 `SUPABASE_SERVICE_ROLE_KEY`가 있어야 한다.
  - 과목별로 차시 자료를 자동으로 열어 주는 도우미는 `sites/`에 있다(음악 Douclass, 사회 아이스크림·Douclass, Selenium). 미술 아트앤컬쳐 도우미는 아직 만들지 않았다(ISSUES ISSUE-006).
  - 실행 방법·화면 기능·저장 위치·지도서 받기는 [README.md](README.md)에 있다.
- **Claude 작업 절차** (아래) — 화면은 `flows/`·`units/` 폴더를 읽는다. 교사가 ✏로 고친 흐름은 따로 저장하며, 자동 준비가 그것을 덮어쓰지 않는다.

교사가 화면 쓰는 법을 물으면 [README.md](README.md)의 "교사용 사용 설명서 (한 장)"를 쉬운 말로 알려 준다. 순서는 이렇다: 날짜·교시 고르기 → ☀ 오늘 준비 또는 🌙 내일 준비 → 지금 할 일 → 메모 → 진도 조정. 연락처 안내는 내 컴퓨터의 `config.json` 안 `phones`에 적힌 내선번호만 보여 준다. 외부 번호나 개인 휴대전화 번호는 코드·문서·저장소에 옮기지 않는다.

데이터 폴더: `내 문서\my-skills-data\teacherlesson-assistant\` (config, units, flows, sessions, publisher_notes). 학생 이름이 들어간 메모·녹음은 이 폴더에만 둔다. 기억(memory)·CLAUDE.md·깃·홈페이지에는 옮기지 않는다.

## 역할 나눔 (토큰 아끼기)

- **날마다 쓰는 기능은 Claude 토큰을 쓰지 않는다.** 단원 개관(`build_units.py`), 진도 조정, AI 준비 자료 모으기는 규칙과 스크립트가 한다.
- **수업 상담이나 긴 글 읽기는 웹 AI**(Claude·Gemini·ChatGPT·NotebookLM)가 한다. 화면의 **🤖 AI와 수업 준비** 단추가 지도서 PDF를 모으고, 질문을 복사하고, AI 사이트를 열어 준다. 학생 메모·녹음은 넣지 않는다.
- **Claude Code(이 스킬)**는 자동화·연결·검토를 맡는다: 지도서 받기·나누기, 진도표 연결, 화면 기능 고치기, 수업 정리.

## Claude 작업 절차

### A. 수업 흐름 — 자동 준비가 기본 (Claude 토큰 0)

"내일 수업 준비해줘"라고 하면 `python prepare_lessons.py --date tomorrow`를 돌린다. 화면의 **🌙 수업 준비** 단추, 아침 bat와 같은 일이다.

- 흐름이 없는 차시마다 지도서에서 그 차시 부분을 가져온다.
- Gemini에게 두 번 묻는다.
  - 첫 번째 요청: 수업 형태·단계·시간을 정한다.
  - 두 번째 요청: 각 단계를 교사 행동·발문·학생 활동·예상 반응·지원·확인점으로 채운다.
- 수업 활동에 맞게 4~8개 단계로 나누고, 시간 합계는 40분으로 한다.
- 지도서에 없는 내용은 "운영 제안"이라고 따로 표시한다. 학생의 구체적인 개인 경험은 지어내지 않는다.
- 보고는 결과 줄(성공·실패·이유)만 한다.
- 사람이 고친 흐름은 덮어쓰지 않는다. `--redo`는 자동으로 만든 흐름만 다시 만든다.

자동 준비가 `Gemini 연결 실패`로 끝나면 같은 요청을 바로 되풀이하지 않는다. 대신 이렇게 한다.

1. 수업 화면에서 그 차시를 고르고 **🤖 AI와 수업 준비 → NotebookLM**을 열어 질문을 붙여 넣는다.
2. 과목 노트북에 그 단원·차시 지도서가 들어 있는지 보고, 맞는 소스만 골라 답을 받는다.
3. 받은 답을 `flows/<record_key>.json`에 저장하기 전에 다음을 확인한다: 지도서 쪽수, 실제 활동 순서, 40분 합계, 단계마다 교사 행동·발문·학생 행동·예상 반응·도움·확인이 있는지.
4. 소스가 없거나 차시가 다르면 흐름을 만들지 않는다. 실패한 이유를 보고한다.

이 대체 방법은 사람이 확인하고 저장하는 것이다. 자동으로 바뀌지 않는다.

자동으로 만든 흐름을 한꺼번에 점검할 때는 `python flow_check.py <flows 폴더> [--guide <지도서 구간.md>]`를 쓴다. 시간 합계·빈 단계·옛 안내와 새 안내가 섞인 곳 등을 표로 보여 줄 뿐, 흐름 파일은 고치지 않는다.

아래 손 절차는 교사가 **그 차시를 콕 집어** Claude에게 직접 만들어 달라고 할 때만 한다.

1. `GET http://127.0.0.1:5180/api/state?date=YYYY-MM-DD`로 Supabase 진도표에서 그날 수업을 찾는다.
2. `http://127.0.0.1:5180/api/pdf/<record_key>`(그 차시 쪽만 잘라 낸 PDF)에서 글을 뽑는다.
   - Supabase에 적힌 경로가 다른 PC의 `pdf_splits`를 가리키면, `teacherlesson-schedule.schedule.resolve_pdf_path()`가 경로의 `N단원`을 보고 같은 단원 폴더, 또는 한 단계 위 학년 폴더에서 원본 지도서를 찾아 준다.
   - 지도서 전체를 통째로 읽지 않는다.
3. `flows/<record_key>.json`을 쓴다. 수업 중에 한눈에 보이도록 지도서 문장을 줄여 쓴다.

```json
{
  "record_key": "...", "subject": "수학", "title": "분수의 덧셈(2)", "publisher": "아이스크림",
  "source": "지도서 p.120-123", "lesson_type": "모둠 탐구", "goal": "학습 목표 한 줄", "materials": ["분수 막대"],
  "steps": [{"name": "관찰하기", "minutes": 5, "teacher_actions": ["자료를 나눠 준다"], "teacher_prompts": ["무엇이 보이나요?"], "student_actions": ["자료를 살펴보고 말한다"], "expected_responses": ["학생마다 다른 관찰 내용을 말할 수 있어요"], "teacher_support": "잘 보이지 않으면 일부를 가려 비교하게 한다", "check": "근거를 들어 말하는지", "tip": "주의점", "flag": "keep 또는 cut(선택)"}],
  "homework": ""
}
```

4. `tip`에는 그 수업의 `cautions`(출판사 주의점)와 `recent_memos`(같은 과목에서 지난번에 고칠 점으로 적은 것)를 실제로 반영한다.
5. 지도서에서 확인하지 못한 부분(빠진 쪽, 스캔한 PDF 등)은 보고한다.

### A-1. 오늘 교시 과목 바꾸기

오늘 예정된 시간에 실제로는 하지 않는 과목이 들어 있으면, **진도 조정 → 과목·차시 바꾸기**에서 다른 과목의 아직 안 한 차시를 고른다. Supabase에 있는 예정 슬롯에서만 동작한다. 확인을 누르면 이렇게 움직인다.

- 고른 차시를 오늘 슬롯으로 옮긴다.
- 원래 있던 과목의 차시는 완료로 바꾸지 않고, 그 과목의 다음 수업 시간으로 넘긴다. 그 뒤 차시들도 각각 다음 같은 과목 슬롯으로 한 칸씩 밀린다. 현재 계획의 끝을 넘는 마지막 차시는 날짜 없는 `planned` 슬롯으로 남긴다.
- 고른 과목에서, 고른 차시보다 앞에 있는 안 한 차시는 완료 처리한다. 고른 차시 뒤의 차시는 그 과목의 기존 예정 슬롯에 순서대로 놓는다.

날짜가 이미 지난 슬롯이거나 실제로 수업했는지 확실하지 않으면 자동으로 바꾸지 않는다. 교사가 차시를 확인하게 한다. 만든 과정은 ISSUES ISSUE-044에 있다.

### A-1b. 남은 수업 다시 짜기 — "진도 조정해줘", "학년말 수업 계획 세워줘", "이번 주 시간표 다시 짜줘"

끝난 과목의 칸에 덜 끝난 과목을 넣는 일. 매주 밀린 진도에도, 학년말에도 같은 순서로 한다. 도구는 `term_replan.py`(경위 ISSUES ISSUE-060).

1. **선생님 말에서 진도를 받는다**: 과목마다 어디까지 했나(교과서 쪽이면 지도서의 `교과서 N~M쪽` 표시로 차시를 찾는다), 더 안 할 과목, 발표 같은 날짜가 있는 일, 시간이 남으면 할 것.
2. **교시는 나이스가 기준**: `python term_replan.py grid <시작> <끝>`. 진도표(Supabase)의 교시는 실제와 어긋나 있을 수 있다. 나이스를 고친 뒤면 [주간학습안내작성]을 한 번 조회해야 새것이 저장된다('읽은 때'를 본다).
3. **움직이면 안 되는 칸부터 둔다**: 전담, 안전교육·진로·동아리(나이스 봉사 기록 날짜와 같은지), 일정 시트의 행사. 주제가 겹치는 자율 칸은 교과와 한 시간에 묶는다.
4. 남은 차시를 세어 빈 칸에 놓고, 맨 끝에는 **밀리면 빼도 되는 활동**을 둔다. 계획은 OneDrive `95. 개인\my-skills-data\teacherlesson-assistant\replan\<시작>_<이름>.json`(두 PC 공용, 모양은 파일 맨 위 설명).
5. `show`(표 + 어긋난 곳) → `apply`(미리보기) → **선생님 확인 뒤** `apply --apply`. 백업이 남고 `undo <백업> --apply` 로 되돌린다. 계획의 메모는 그 교시 화면에 `📌 계획:` 으로 보인다.
6. 끝나면 실제로 어떻게 됐는지 계획 파일과 견주어 반성 한두 줄을 ISSUES ISSUE-060 에 잇는다.

### A-2. 단원 개관 — 자동 (Claude가 판단하지 않음)

`py -3.13 build_units.py`를 돌린다(bat가 12시간마다 실행한다).

- 단원 흐름은 진도표 행을 그대로 묶어 만든다.
- 단원 개관 PDF는 1차시 지도서에서 첫 차시 앞부분을 규칙(`LESSON_START`)으로 잘라 만든다. 수학처럼 나눈 결과에 plan 묶음이 있으면 그것을 쓴다.
- `summary`·`goals`·`cautions`·`assessment` 칸에 내용이 있으면 보여 주고 지우지 않는다. 하지만 Claude가 새로 쓰지는 않는다.

### A-3. NotebookLM 소스 — "NotebookLM 소스 만들어줘" (학기 초·새 지도서를 받은 뒤)

`py -3.13 notebook_sources.py [과목…] [--all]`을 돌리고, 나온 줄(구간 수·단어 수·PDF 없음·⚠ 한도)을 그대로 보고한다. Claude가 소스 내용을 읽거나 요약하지 않는다.

- "구간 1개"로 나온 단원은 차시 표시를 찾지 못한 것이다. 그 PDF에서 차시 머리 모양을 확인하고 `KOREAN_LESSON`/`STAGE` 규칙을 고친다.
- 업로드와 노트북 주소 등록은 교사가 한다(README).

차시 번호가 비어 있다고 그 행을 버리지 않는다. 지도서 전체를 Gemini에 넘기지도 않는다. `build_units.infer_lesson_numbers()`는 앞뒤 번호 사이에 빈 행의 수가 딱 맞을 때만 번호를 짐작해 채운다. NotebookLM 소스를 만든 뒤에는 `prepare_lessons.lesson_section()`이 그 차시 번호 범위, 또는 번호 없는 단계 제목으로 맞는 구간을 가져오는지 확인한다.

- 번호 없는 단계 제목 단원(국어 3.5 매체 등)의 연결 방법과 사례는 ISSUES ISSUE-025에 있다.

### B-0. 미술 아트앤컬쳐 사이트 — 도우미 만들기 기다리는 중

경로, 진도가 어긋난 곳, 할 일은 ISSUES ISSUE-006에 있다. 도우미를 추가할 때는 로그인 값을 코드나 config에 넣지 않는다. 먼저 공용 Chrome 프로필에 로그인되어 있는지 확인한다. 진도를 자동으로 고치지 말고, 실제 진도부터 확인한다.

### C. 수업 정리 — "오늘 수업 정리해줘"

1. `sessions/<날짜>/*.json`을 읽고 과목별로 잘된 점·고칠 점을 요약한다.
2. 같은 출판사에서 되풀이되는 특징(예: "아이스크림: 활동은 재밌지만 개념 설명이 단순")은 `publisher_notes.json`에 넣을 후보로 보여 준다. **교사가 동의한 것만** 넣는다.
3. 🙋 학생 발표 메모는 `observations/<학기>.csv`(날짜, 과목, 차시, 학생, 내용)에 모은다. 평가 문구로 자동 변환하지 않는다. 그것은 `classmanage-student-eval-generator`가 하는 일이다.
4. 진도가 실제와 다르면 화면의 진도 조정 단추를 안내한다. 진도(Supabase)를 바꾸는 일은 교사가 확인한 뒤에만 한다.
5. 녹음은 `python transcribe.py --date <날짜>`(내 PC의 faster-whisper가 설치돼 있을 때)나 클로바노트 등으로 받아쓴다. 받아쓴 글이 있으면 함께 분석한다. 2026-12-20에 67분·2분대 녹음을 Cohere Transcribe 2와 Whisper large-v3로 GPU 전사해 보았으나, 사람 기준 대본과 대조하지 않아 정확도 수치는 없다. 같은 모델 재실행은 독립 검증이 아니다. 전사 모델·VAD·교차 검토는 [공용 전사 노하우](../../docs/knowhow/transcription.md)와 ISSUE-008을 따른다.

### D. 알림장 — "알림장 올려줘"

v0.1은 "복사하고 하이클래스 열기"까지만 한다. 자동으로 올리는 기능은 ISSUES ISSUE-008의 첫째 항목에 있다. 올리기 전에는 반드시 교사에게 확인한다.

### E. 지도서 받기 — "지도서 받아줘"

`teacherlesson-guide` 스킬로 옮겼다. `python ..\teacherlesson-guide\download\guide_download.py <과목…>`을 돌린다(selenium이 설치된 Python). 이어서 같은 스킬의 splitter, 그다음 mapper 순서로 한다.

### F. 수업 메모 동기화 — 부품만 있고 아직 연결 전

`memo_sync.py`는 수업 메모를 Supabase `lesson_memos` 표에 올리고(`push_session`), 다른 PC에서 올린 메모를 받아 `sessions/` 파일에 합친다(`pull`). 서버(`assistant_server.py`)와 아침 bat에는 **아직 연결하지 않았다**. 연결하기 전에 교사가 결정해야 한다(TASKS T49: 📝·🔧·🎤 자유 글 메모에 학생 이름이 있으면 그대로 올라간다).

- 명령: `python memo_sync.py pull [--days N | --since YYYY-MM-DD | --all] [--if-older 시간]`, `python memo_sync.py flush`. 주소와 키는 중앙 `.env`에서 읽으며 화면에 출력하지 않는다.
- 🙋 학생 메모(`student`)는 절대 올리지도 받지도 않는다. 다른 종류도 빼고 싶으면 `.env`에 `TEACHERLESSON_ASSISTANT__MEMO_SKIP_KINDS=step,sys,adj`를 적는다(올리기만 막는다).
- 같은 메모는 `memo_key`로 한 번만 들어간다. 받은 메모에는 서버가 준 키를 그대로 저장해 둔다. 키를 다시 계산하면 적은 시각(`at`)이 달라 다른 값이 나오고 중복이 생기기 때문이다. 그래서 저장된 키가 있으면 그것을 쓴다.
- 실제 DB로 올리거나 받는 일은 교사가 확인한 뒤에만 한다. 시험은 가짜 서버(`tests/test_memo_sync.py`)로 한다.

### G. 신고·제안 읽기 — "신고 확인해줘"·"제안 확인해줘"

1. `python feedback.py list` 로 아직 안 본 것을 본다(`--all` 은 처리한 것까지). 번호는 `<시각>-<report|idea>`.
2. 한 건은 `python feedback.py show <번호>` — `README.txt`(그때 화면·글), `errors.txt`(문제 신고만: 최근 30분 서버 오류·화면 오류), `state.json`, 맨 끝에 화면 사진 `screen.png` 경로(사진부터 본다). 신고면 오류에 나온 주소·함수부터 따라간다.
3. 고치거나 ISSUES 로 옮긴 뒤 `python feedback.py done <번호> [메모]`. 폴더는 지우지 않는다(처리한 것 100개 넘으면 오래된 것부터 자동 정리, 안 본 것은 안 지움).
4. **글·화면 사진에 학생 이름·전화번호가 있을 수 있다.** 저장소(ISSUES·커밋·PR)에 옮길 때는 `학생A` 처럼 바꾸고, `feedback/` 안 파일은 올리지 않는다.

## 고칠 때

- 신고·제안 화면을 고쳤으면 `python skills/_shared/teacher_check.py run feedback_click` (저장소 맨 위에서, 약 20초).
- 화면을 고쳤으면 `C:\Python313\python.exe checks/class_click.py`(교시 바꾸기·완료·저장 실패·복사 막힘을 진짜로 눌러 봄, 진도표에는 안 씀). 시험 여러 개와 크롬 점검을 한꺼번에 돌리면 3초 제한(`TimeoutError: timed out`)으로 틀릴 수 있다 — 따로 한 번 더.
- 화면에 새로 쓰는 임시 상태(안 보낸 녹음·저장 못 한 글)는 `web/update.js` 의 `suHardReason` 에도 더한다. 안 그러면 새 판으로 바뀌며 사라진다.
- 켜 둔 서버는 새 판이 오면 스스로 다시 켠다(`self_update.py`·`web/update.js`, ISSUE-061). 저절로 바꾸면 안 되는 새 상태(녹음처럼 끊기면 안 되는 일)를 만들면 `suBusyReason`·`Updater.blocker` 에 더한다. 고쳤으면 `C:\Python313\python.exe checks/restart_click.py`(약 20초). `supervise` 자체를 고친 날만 손으로 껐다 켠다.
- 시험은 통과하는데 진짜 키보드로는 단축키가 안 먹음 → 윈도우는 두 번째 Shift 를 `repeat: true` 로 주는데 가짜 키는 안 그럼 → 키 동작을 고치면 `C:\Python313\python.exe checks/shift_real_keys.py` 로 진짜 키를 눌러 본다(→ ISSUE-063)
- 창은 하나만 남는다(`web/single.js`). 창을 닫으면 잃는 새 상태를 만들면 `suBusyReason` 에 더한다 — 여기 없으면 옛 창이 그대로 닫힌다. 켜 둔 창을 다시 쓰므로 '켤 때 한 번'만 하는 일은 `update.js` 의 `onFocus` 에도 필요한지 본다(어제 날짜가 남을 뻔함, → ISSUE-064)
- '전부터 실패하던 시험'이라고 넘기려 할 때 → `ModuleNotFoundError` 면 그 기능이 이 PC 에서 진짜로 안 되는 것 → 부품부터 깔고 눌러 본다(→ ISSUE-065)
- 새 부품을 `import` 하면 → 이 PC 에만 있어 되는 것일 수 있다 → `requirements.txt` 와 `deps.py` 의 `BROKEN` 에 적는다(적어야 다른 PC 가 켜질 때 스스로 깖). 켜는 길(`main`·`takeover`)을 고쳤으면 `checks/clean_python.py on` 으로 텅 빈 파이썬에서 켜 본다(→ ISSUE-065)
- 새 단축키는 `web/keys.js` 묶음에 `addShortcut('KeyX', 이름, 함수)` 로 더한다. `Ctrl`·`Alt` 조합은 만들지 않는다(크롬·PC 전역 단축키와 겹침, 교사 요청 2026-12-25).
- 신고·제안 화면은 새 파일(`feedback.py`·`web/feedback.js`)로 나눴다. `assistant_server.py` 에는 `FEEDBACK_ERRORS`·`_json` 의 오류 기록·`handle_error`(`_Server`)·`feedback_save` 뿐이고, `index.html` 에는 📣 단추와 스크립트 한 줄뿐이니 기능을 늘릴 때도 새 파일 쪽을 고친다.
- 화면이 보내는 값은 `feedback.clean_client` 의 **허용 목록**만 받는다(날짜·교시·과목·차시 이름·화면 크기·화면 오류). 새 값을 늘릴 때 메모·이름이 섞이는 칸은 넣지 않는다 → 시험 `tests/test_feedback.py`.

## 연결되는 스킬

- `teacherlesson-schedule` — 옛 Google Sheets 진도표·수업배치. 진도 원본은 이제 Supabase(`supabase_schedule.py`)다. config의 `schedule_backend`가 `supabase`가 아닐 때만 옛 진도 서버를 쓴다.
- `teacherlesson-from-neis` — 나이스 주간학습안내(보결·시간표 변경)
- `teacherlesson-guide` — 지도서 받기·나누기·진도표 행 만들기
- `admin-hitalk-sender` — 하이클래스 자동 전송 참고
- `util-notebooklm` — 긴 지도서에서 찾기(Gemini CLI), 쪽 잘라내기, NotebookLM 소스, 노트북 목록. 지도서를 통째로 읽어야 할 것 같으면 먼저 `nlm.py find`를 쓴다.
