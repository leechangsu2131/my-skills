---
name: classmanage-semester-grading
description: "학기말 성적처리 종합 도우미. 학교 과정중심 평가계획·나이스 성취기준별 평가 항목(무엇을 평가하나) → 수행평가지(출판사 CD·사이트)·홈페이지 단원평가 채점(Supabase)·class-manage 관찰 기록·수업 비서 진도·1학기 입력 글을 학생별로 모아 → 성취수준 단계 초안, 교과 평어·행동특성·창체 초안 → 점검 → 나이스(성취기준별 평가·학기말종합의견·행동특성및종합의견·창의적체험활동) 입력까지. '학기말 성적처리', '성적 입력', '수행평가 결과 나이스', '성취수준 입력', '평어 써줘', '행발 써줘', '창체 써줘', '나이스에 성적 넣어줘', '평가계획 확인' 같은 요청에 사용한다."
metadata:
  category: 학생 기록·평가
  status: 개발
  version: v0.1.0
  summary: 학기말 성적처리 종합 흐름 — 학교 평가계획·나이스 평가 항목을 기준으로 수행평가지·단원평가·관찰 기록·1학기 글을 학생별로 모아 성취수준·평어·행발·창체 초안을 만들고, 점검한 뒤 나이스에 넣는다.
---

# 학기말 성적처리 도우미 (classmanage-semester-grading)

학기말에 담임이 하는 성적처리를 한 흐름으로 묶는다. **무엇을 평가해야 하는지는 학교 평가계획과 나이스가 정하고**, 이 스킬은 그 항목마다 근거(수행평가지·단원평가 점수·관찰 기록)를 찾아 붙여 성취수준과 글 초안을 만든 다음, 교사 확인을 거쳐 나이스에 넣는다. 날마다 쓰는 계산·정리는 스크립트가 하고, Claude 는 연결 확인·글쓰기·검토를 맡는다.

```
 학교 평가계획(hwpx/docx) ─┐                         ┌─ 출판사 CD 수행평가지·채점 기준 (find_materials)
 나이스 성취기준별 평가 ───┴→ 평가 항목 ─→ 평가계획 ─┼─ 홈페이지 단원평가 채점(Supabase unit_test_*)
     (eval_plan / neis items)            (plan init) └─ class-manage 관찰 기록·수업 비서 진도·1학기 글 (collect)
                                               │
                       단계배정표.md(성취수준) ┤ (plan draft)        ← 교사가 고친 칸은 다시 만들어도 지켜짐
              평어자료/<과목>.md · 학생별/*.md ┤ (plan brief, collect) → Claude 가 초안/교과평어·행동특성·창체.md 작성
                                     점검.md ┤ (check)
                                       나이스 ┘ (neis_grading: 읽기·백업 → 미리보기 → 교사 확인 → 저장 → 다시 읽어 확인)
```

> **나이스를 만지기 전에** [docs/knowhow/neis.md](../../docs/knowhow/neis.md) §0 을 읽는다(여러 나이스 스킬 공용 노하우). 막히면 오류 문구로 그 파일을 검색한다. 아래 '나이스 화면 정보'는 이 스킬이 쓰는 화면의 칸 이름이다.

## 언제 쓰나 / 다른 스킬과 나눔
- 학기말(7월·12월) 성적처리 전체, 또는 그 일부(성취수준만, 평어만, 나이스 입력만).
- 다른 스킬과의 관계
  - `teacherlesson-assistant`(수업 비서) — 진도(`lesson_*` 표)로 이번 학기에 실제 배운 단원·평가 차시를 알고, 🙋 발표 메모(`observations/*.csv`)를 근거로 쓴다. 미술(아트앤컬쳐)·음악(Douclass)처럼 CD 가 없는 과목의 수행평가지는 수업 비서의 사이트 도우미(`sites/`)로 그 차시 화면을 열어 교사가 받는다. 수업 비서 코드는 고치지 않는다.
  - HomePage 저장소 단원평가(`tests/`, `unit-test-html-builder-light`) — 학생이 낸 답(`unit_test_submissions`)과 채점(`unit_test_item_results`, 평가 요소별 `unit_test_topic_results`)을 읽는다. 채점은 그쪽 절차로 먼저 끝낸다.
  - `classmanage-student-eval-generator` — 평어 문체 원칙. 이 스킬의 `references/writing-guide.md` 가 학기말용으로 구체화한 것.
  - `classmanage-evaluate-to-neis` — 1학기(2026-06)에 쓴 옛 절차·노하우. 나이스 입력은 이제 이 스킬의 `neis_grading.py` 를 쓴다(같은 방식을 CDP 로 옮기고 백업·미리보기·저장 확인을 더함).
  - `admin-neis-bot` — 9222 Chrome 띄우기(`launch_chrome.bat` — 프로필은 `%LOCALAPPDATA%\my-skills\chrome-9222` 하나, `docs/knowhow/neis.md`), 나이스 로그인(인증서 — 프로필이 있어도 Chrome 을 새로 켜면 다시 로그인)·EVPN 주의.
  - i-Scream 과목별 평가 사이트 입력은 `classmanage-iscream-evaluate`.

## 준비
- Python 3.10+. 근거 모으기·계획·점검은 표준 라이브러리만 쓴다.
  - 나이스 연결: `python -m pip install websocket-client`
  - hwp 수행평가지 글 읽기: `python -m pip install olefile` (없으면 hwp 를 건너뛰고 파일 이름으로만 찾음), pdf 는 `pymupdf`
- 중앙 `.env`: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`(읽기만 함).
- 학생 명단: 수업 비서와 같은 `OneDrive\95. 개인\my-skills-data\teacherlesson-assistant\학생명단.csv`(열 `번호,이름`). 다른 곳이면 `--roster` 나 설정 `ROSTER`.
- 이 스킬 설정(모두 선택, 중앙 `.env` 에 `CLASSMANAGE_SEMESTER_GRADING__키`):

| 키 | 기본 | 뜻 |
|---|---|---|
| `TERM` | 오늘 날짜로 정함 | `2026-2` 처럼 학기 |
| `TERM_2_START`·`TERM_2_END` (1학기는 `TERM_1_…`) | 08-01~다음 해 02-28 | 학기 날짜 범위 |
| `CD_ROOT` | 바탕 화면 `cd` | 출판사 CD(지도서 자료) 폴더 |
| `GUIDE_ROOT` | 환경 변수 `GUIDE_ROOT`, 없으면 `D:\지도서` | 수업 비서가 받아 둔 지도서 폴더 — `find_materials.py find --subject` 가 CD 결과 뒤에 보여 줌 |
| `SPECIALIST_SUBJECTS` | `영어,과학,체육` | 전담 과목(평가계획에서 건너뜀 — 1학기에 그렇게 함). 항목별로는 평가계획.json 의 `skip` |
| `LEVEL_CUTS` / `LEVEL_CUTS_4` | `90,70` / `90,80,60` | 단원평가 득점률 → 3단계 / 4단계 경계 |
| `MIN_RECORDS` | `2` | 관찰 기록으로 `(추정)` 하려면 필요한 최소 건수 |
| `FEW_RECORDS` | `5` | 이보다 기록이 적은 학생을 '근거 부족'으로 알림 |
| `LIMIT_BYTES` (`LIMIT_COMMENTS`·`LIMIT_BEHAVIOR`·`LIMIT_CREATIVE`) | `1500` | 나이스 글 한도(한글 3바이트). **그해 기재요령으로 확인해 맞춘다** |
| `NEIS_TAB`, `CDP_PORT` | 없음, `9222` | 특정 나이스 탭만 쓰기 |

## 작업 폴더 (`OneDrive\95. 개인\my-skills-data\classmanage-semester-grading\<학기>\`)
학생 이름이 들어간 것은 모두 여기에만 둔다(저장소·기억·홈페이지·공유 문서에 옮기지 않는다).
- 교사 결정(2026-12-02): 학생 명단과 같은 **OneDrive 개인 폴더**에 둬서 다른 PC·다른 Windows 계정에서도 같은 OneDrive 면 그대로 이어서 한다. 경로는 `%OneDriveCommercial%`(없으면 `%OneDrive%`)로 찾고, OneDrive 에 `95. 개인` 이 없으면 `내 문서\my-skills-data\…` 를 쓴다. 다른 곳을 쓰려면 설정 `WORK_DIR`.
- 그 PC 에만 맞는 것(CD 목록 `cd_index.json`·평가지 글 캐시·나이스 전용 탭 번호)은 `내 문서\my-skills-data\classmanage-semester-grading\` 에 둔다.

| 파일 | 만드는 것 | 내용 |
|---|---|---|
| `evidence.json`, `수집_요약.md`, `학생별/NN_이름.md` | `collect.py` | 근거 묶음, 학생×과목 기록 수·근거 부족 학생·단원평가 채점 상태·배운 단원, 학생 한 명의 모든 근거 |
| `학교_평가계획.json/.md` | `eval_plan.py` | 학교 평가계획의 시기·성취기준·단원·평가 요소·방법·단계별 기준 |
| `나이스_평가항목.json/.md` | `neis_grading.py items` | 나이스 성취기준별 평가 화면의 과목·영역·성취기준·단계 문장·입력 현황 |
| `평가계획.json/.md` | `plan.py init` (✎ 교사·Claude 가 고침) | 항목마다 붙인 수행평가지·단원평가·교사 단계·관찰 낱말·건너뛰기 |
| `단계배정표.md`, `levels.json` | `plan.py draft` (✎ 교사가 고침) | 성취기준별 학생 단계 — 나이스에 넣는 파일. 아래에 칸마다 근거 |
| `평어자료/<과목>.md` | `plan.py brief` | 과목별 평어 쓰기 자료 |
| `초안/교과평어.md`·`행동특성.md`·`창체.md` | Claude (✎ 교사) | 나이스에 넣는 글 |
| `점검.md` | `check.py` | 진행 현황과 점검 결과 |
| `나이스_백업/*.json/.md` | `neis_grading.py` | 저장 전 나이스 값, `read` 로 내려받은 값 |

이 PC 캐시(학기와 무관, `내 문서\my-skills-data\classmanage-semester-grading\`): `cd_index.json`(CD 평가 파일 목록), `cd_text_cache.json`(평가지 앞부분 글), `neis_tab.txt`(전용 나이스 탭).

## 절차 (Claude 가 따라 하는 순서)

모든 명령은 `skills/classmanage-semester-grading/scripts` 에서 실행한다. 처음이거나 이어서 할 때는 먼저 `python check.py` 로 진행 현황을 본다. 학교의 성적처리 연수물(일정·기재 규칙)이 있으면 읽어 작업 폴더 `학교_일정.md` 에 요약해 두면 `roadmap` 이 진행계획 뒤에 붙인다. 바탕 화면용으로는 `실행_성적처리_점검.bat`.

**한 번에 끝내지 않는다**(교사 결정 2026-12-02: 평가계획 항목을 하나씩, 날짜를 정하지 않고 준비되는 대로). 1~3단계를 한 번 돌린 뒤 `python plan.py roadmap --deadline <입력 마감>` 으로 `진행계획.md`(준비 → 과목별 성취수준 → 과목별 평어 → 행발 → 창체 → 마무리 순서표, 마감은 참고)를 만들고, 할 수 있는 것부터 한다. 평가 시기가 아직 안 온 항목은 평가가 끝나는 대로 넣는다. 다시 시작할 때는 `진행계획.md` 의 체크와 `python check.py` 로 어디까지 했는지 본다.

### 0. 출결 먼저 (교사 2026-12-07: "나이스 출결처리는 제일 먼저 해야 할 일")
```powershell
python neis_grading.py attendance                              # 읽기만: 출결_대조.md (작업 폴더)
python neis_grading.py attendance --apply --confirm APPLY_NEIS # 교사가 표를 보고 "넣어" 한 뒤에만
```
- 학생부 출결상황·생활통지표·종합일람표가 [학적]-[출결관리]-[출결관리](일일출결)와 월 마감에서 나온다. **결석신고서·교외체험학습이 '완결'돼도 일일출결에 저절로 들어가지 않는다** — 2026-2 에 2학기 신청서 39건 중 일일출결에 들어간 것은 1일뿐이고 8~12월 마감 0달이었다(1학기는 모두 마감).
- `attendance` 는 학기 달마다 일일출결을 [조회]만 하고, 결석신고서·교외체험학습·지각조퇴결과신고서 목록(번호·종류·기간·결재 상태만, 이름·사유·보호자는 읽지 않음)과 맞춰 `출결_대조.md`(월별 수업일·마감, 신청서별 넣을 날)를 만든다. 수업일은 일요일과 학사일정 휴업일(행사 코드 0 = 개학식처럼 수업하는 날은 뺌)을 뺀 날로, 나이스 수업일수와 맞는지 표에 나온다.
- `--apply`: [연속입력(결석)] 모드에서 **빈 칸만** 그 날 칸의 클릭 처리기를 불러 넣는다 — 이 모드는 칸을 누르면 바로 저장되고 **다시 누르면 지워진다**. 칸마다 다시 조회된 기호로 확인하고, 예상 밖이면 멈춘다. 기본은 결재 '완결' 신청서만, 오늘까지만(`--include-pending`, `--upto`). 마감된 달은 건너뛴다.
- 종류 → 기호: 질병결석 ♡, 미인정결석 ♥, 기타결석 ▲, 인정결석·교외체험학습 △(출석인정). 지각·조퇴·결과(교시 단위)와 신청서 없는 결석은 선생님이 화면에서.
- 넣은 뒤: {비고등록}에 사유(학교 연수물: 결석·지각·조퇴·결과 사유), 증빙서류 확인, 지난 달까지 {마감}(결재). 기타결석은 1일이라도 특기사항, 개근은 학생부 반영 때 자동.
- **결석 누계(특기사항 대상 10회)는 [출결특기사항등록] 조회 숫자로** 정한다. 일일출결만 세면 전입생의 전 학교 결석이 빠진다(ISSUE-016). 수업일수도 여기서 확인.
- 자료반영 전에 결석 0일 학생만 추려 하이톡·문자에서 지각·조퇴를 찾아본다 — 신고서가 없으면 '개근'으로 잘못 나온다(ISSUE-016).

### 1. 근거 모으기
```powershell
python collect.py            # --term 2026-2, --roster <csv>
```
- Supabase `class-manage`(이번 학기 + 같은 해 1학기 생활·행동 기록), 단원평가 제출·채점, 수업 비서 진도(완료 차시), 발표 메모, 1학기에 쓴 평어·행발·창체 파일(`classmanage-evaluate-to-neis`·`classmanage-iscream-evaluate` 데이터 폴더의 `<해>_1학기_*.md`)을 학생별로 묶는다.
- 여러 학생 이름이 적힌 관찰 기록은 `학생별/*.md` 에서 '여러 학생이 함께 나오는 기록'으로 따로 묶인다(과목별 긍정·관찰필요 건수와 `(추정)` 계산에 안 들어감. 평어자료·확인표에는 경고를 붙여 보여 줌) — 문장을 읽고 누구의 행동인지 가려서 쓴다.
- 보고는 화면에 나온 숫자만(학생 번호·건수). `수집_요약.md` 의 '근거 부족 학생'과 '미채점 단원평가'를 교사에게 알린다. 채점이 안 된 단원평가는 HomePage 쪽 채점 절차를 먼저 하자고 한다.

### 2. 무엇을 평가하나 — 학교 평가계획 + 나이스
```powershell
python eval_plan.py "<바탕 화면>\3학년 2반\2026학년도 3학년 2학기 과정중심 평가 계획 (제출).hwpx"
python neis_grading.py items     # 나이스 '교과평가 > 성취기준별 평가' 화면을 열어 둔 상태에서(읽기만)
```
- 학교 평가계획은 hwpx·docx 를 읽는다(hwp 는 한글에서 hwpx 로 저장, pdf 는 줄이 끊겨 안 됨). 같은 내용을 나이스에도 옮겨 두었으므로, 나이스 항목이 있으면 **단계 이름은 나이스를 기준**으로 하고 학교 평가계획에서 시기·단원·평가 요소·기준 문장을 가져온다. 계획에는 있는데 나이스에 없는 성취기준은 `plan.py init` 이 알려 준다.
- `items` 는 과목·영역·성취기준 콤보를 차례로 바꿔 [조회]만 누른다(저장 안 함). 화면에 저장 안 한 고침이 있으면 멈춘다.

### 3. 평가 계획 — 항목마다 근거 붙이기
```powershell
python plan.py init        # 이미 있으면 고친 칸은 두고 새 항목만 더함(--force: 다시 추천)
python find_materials.py find --subject 수학 --sem 2 --unit 5 --kind 수행
# --subject 를 주면 지도서 폴더의 그 과목 파일도 나온다(과목·학기로만 거름). CD 에 없는 과목은 여기부터 본다
python find_materials.py text "<평가지 경로>"     # 평가 과제·관점·채점 기준 읽기
```
- `평가계획.md` 를 읽고 **추천 연결을 확인**한다: 수행평가지가 그 성취기준·평가 요소와 맞는지(`find_materials.py text` 로 '평가 과제·평가 기준' 확인), 단원평가가 같은 단원인지. 틀린 연결은 `평가계획.json` 의 `materials`·`evidence` 를 고치고 `python plan.py show`.
- 학교 평가계획의 단원 번호와 교과서(CD) 단원 번호가 다를 수 있다(2026-2 수학: 계획 '4. 들이와 무게' = CD 3-2-5). 추천은 평가지 첫 줄의 단원 이름을 먼저 본다.
- CD 에 없는 과목(2학기 사회·미술·음악 등)은 수업 비서 사이트 도우미로 그 차시를 열어 교사가 평가지를 받게 안내하고, 받은 파일 경로를 `materials` 에 적는다.
- **종이·관찰로 한 수행평가 결과**는 교사에게 받아 `manual` 에 `{"학생 이름": "잘함"}` 으로 적거나, 다음 단계의 `단계배정표.md` 를 교사가 직접 고치게 한다.
- 관찰 기록이 그 과목 전체가 아니라 특정 활동에만 관련되면 `keywords` 에 낱말을 적는다.
- **학급 게시판 글**(HomePage `board-post`: Supabase `bd_posts`·`bd_comments`, 작성자 `gt_students`)도 국어 쓰기·매체 단원 근거가 된다(2026-2 국어 [4국06-03]·[4국03-03]). 사진은 올린 지 **30일 뒤 자동 삭제**되므로 평가에 쓸 거면 그 전에 작업 폴더로 받는다.

### 4. 성취수준 초안
```powershell
python plan.py draft
python check.py levels "<작업 폴더>\단계배정표.md"
```
- 정하는 순서: 교사(`manual`·단계배정표에서 고친 칸) → 단원평가 득점률(`LEVEL_CUTS`) → 관찰 기록 긍정/관찰필요 비율 `(추정)` → `확인필요`.
- `확인필요`·`(추정)` 칸 수를 과목별로 교사에게 보이고 정해 달라고 한다. **`(추정)` 칸은 나이스 입력에서 기본으로 건너뛴다** — 교사가 확인한 칸은 `(추정)` 표시를 지우고, 추정 그대로 넣기로 하면 `neis_grading.py levels … --include-inferred`.
- 미응시 학생은 `미응시` 라고 적으면 나이스 칸을 비워 둔다.
- **홈페이지 HTML 수행평가에 서술형이 많아 채점이 0일 때**(2026-12-08 사회): Supabase 에 쓰지 않고 작업 폴더 `채점/` 에서 Claude 가 문항 기준표(`unit_test_items.grading` 의 rubric·scoreSteps)대로 채점 초안 → 교사 확인 칸(기준표가 '교사 확인'이라 한 같은 뜻 표현, 단계 경계)을 까닭과 함께 보이고 → 성취기준별 득점률로 평가계획 `manual`. 서술형 단계 점수(상=만점·중≈⅔·하≈⅓)는 경계 **80/50** 이 단계와 맞는다(90/70 은 노력요함이 절반을 넘음). 학생이 오답노트에서 점수를 보게 하려면 `unit_test_item_results` 쓰기는 따로 교사 허락.
  - 답안 받기: `python grading_answers.py fetch <시험id…>` → `채점/<시험>_문항.json`·`_답안.json`(번호만, 있던 파일에 더함). 채점 스크립트는 작업 폴더 `채점/_grade_<과목>.py`(학생 판정이 들어가므로 저장소 밖), 결과 `채점/<시험>_채점초안.json`(`scores`).
  - **채점 뒤에 늦게 낸 학생**: `collect.py` 가 '⚠ 채점 초안 뒤에 새로 냄'으로 알린다(`python grading_answers.py status` 는 다시 낸 것까지) → `fetch` → 채점 스크립트에 그 번호 판정·확인 칸 → 평가계획.json `manual`(미응시 → 단계) → `plan.py draft` → 그 과목 `levels` 미리보기. 그 학생 평어가 이미 [확인]됐으면 고칠지 교사에게 묻는다.

### 5. 글 초안 — 교과 평어 · 행동특성 · 창체

> **AI 가 만든 글을 확인 없이 그대로 입력하는 것은 금지**(근거: 2026 학교생활기록부 자체 점검표 2-② '…AI를 활용하여 생성한 자료를 서술형 항목에 그대로 입력하는 행위'). 그래서 글은 반드시 **확인 절차**를 거친다: Claude 초안 → `python check.py review <초안>` 확인표(글 + 근거 + 점검) → 교사가 근거·직접 관찰과 대조해 고치고 그 학생 머리 줄에 `[확인]` 표시 → `[확인]` 이 붙은 글만 `neis_grading.py` 가 입력한다(없으면 건너뜀). Claude 는 `[확인]` 을 스스로 붙이지 않고, 고친 글에서는 떼어 다시 확인받는다. 선생님이 대화에서 그 글들을 **확인했다고 분명히 말하면**(2026-12-15 "확인했어 … 나머지는 저장해줘") Claude 가 붙여도 되지만, 그 말과 날짜를 초안 파일 맨 위에 적는다.
```powershell
python plan.py brief            # 평어자료/<과목>.md
```
- Claude 가 `references/writing-guide.md` 를 지켜 쓴다. **한 번에 과목 하나**(평어자료 한 파일)만 읽고 `초안/교과평어.md` 의 `## 과목` 아래 `**번호. 이름**` 묶음으로 쓴다. 학생마다 단계에 맞는 기준 문장을 실제 관찰·점수로 구체화하고, 1학기 평어와 같은 말을 되풀이하지 않는다.
- 행동특성: `학생별/NN_이름.md`(이번 학기 기록 + 1학기 생활·행동 기록 + 1학기 행발)와 `neis_grading.py read behavior` 로 받은 지금 나이스 글을 읽고 `초안/행동특성.md` 의 `## 행동특성 및 종합의견` 아래에 쓴다. **나이스 칸 전체를 바꾸므로 1학기 글을 수정·보완·추가한 학년 전체 글**이어야 한다. 창체도 같다(1학기 글 + 2학기 내용).
- **1학기 글의 기준은 나이스다**: 행발·창체를 쓰기 전에 `neis_grading.py read behavior`·`read creative` 를 먼저 받으면 `collect.py` 가 파일보다 그 글을 우선한다(2026-2: 1학기 글 파일의 마지막 판이 나이스 최종 글과 2명분 달랐고, 전입생은 이전 학교 행발·창체가 나이스에 있었다). 전입생도 나이스에 이전 학교 글이 있으면 그 글에 이어 쓴다.
- **지난 학년 행발 참고**(2026-12-15): 나이스 [학생부조회및출력] → 19명 체크 → [전체출력] → 인쇄 미리보기 'PDF로 저장'(선생님) → `python prev_behavior.py "<pdf>"` → `참고/지난학년_행발.json`(1·2학년 글, 화면엔 숫자만). AI 가 PDF 를 읽지 않는다. 학교 PC 의 Privacy-i 가 저장한 PDF 를 `.pdf.pia` 로 암호화하면 선생님이 Privacy-i 로 푼 뒤에 돌리고, 다 뽑으면 PDF 는 지운다. 지난 담임 글은 성격·강점의 흐름만 참고하고 옮겨 쓰지 않는다.
- **행동특성 누가기록**(2026-12-16): 행발을 [확인]한 뒤 `초안/누가기록.md` 에 `**번호. 이름**` + `- (M/D) 한 문장` 줄로 쓴다. 선생님 기준: **근거는 약해도 되고 학부모에게 공개되지 않으니 있었던 생활지도 일은 넣는 것이 권장, 다만 행발 문장(성품·생활·기대)과 이어져야 한다** — 행발 문장마다 받쳐 주는 날짜 줄이 있게, 기록이 없으면 그 무렵 수업 날짜로 적고 줄 끝에 `〔행발〕`(나이스로 안 감). 다른 학생 이름은 쓰지 않는다. 이미 있는 줄 고치기는 `- (M/D) 옛 글 ⇒ [(M/D)] 새 글`. 날짜가 그 학생 결석일이면 나이스가 경고하고 스크립트가 취소·멈춤 → 출석한 날로 바꾼다.
- 창체: `초안/창체.md` 에 `### 가. 자율·자치활동 및 동아리활동` / `### 나. 진로활동` 으로 나눠 쓴다(나이스 영역 코드 20 / 14).
- **행발·창체 전에 이번 학기 생활 기록 수부터 센다**(`학생별/*.md` 의 '(과목 없음·생활)'). 적으면 지어내지 말고 작업 폴더에 `2학기_행발창체_메모.md`(학생마다 1학기 행발 핵심 + 교사가 낱말로 채울 2학기 모습·역할·진로 칸, 반 전체 임원·진로활동)를 만들어 교사 기억을 먼저 받는다(2026-2 교훈).
- 교사에게만 보일 메모는 `## 교사 참고` 제목 아래에 둔다 — 이 제목 아래는 나이스로 가지 않는다(`작성 기준`, `메모`, `요약` 제목도 같음).
- 기록이 적은 학생은 지어내지 말고 교사에게 물어볼 거리를 남긴다(`○○` 표시 → 점검에서 걸림).

### 5-1. 수행평가가 없는 항목 → HTML 평가 꾸러미
```powershell
python assess_pack.py           # 수행평가_HTML/: 00_현황.md, 01_에이전트_프롬프트.md, <시험id>/(항목.md·pdf·hwpx·글·원본), 수행평가_HTML_<날짜>.zip
```
- **맡기는 법(교사 결정 2026-12-02)**: zip 에 단원평가 빌더 도구 사본(`G:\내 드라이브\Skill\unit-test-light\`, 설정 `UNIT_TEST_TOOLS`)이 함께 들어가므로 **어느 claude.ai 대화에서나** zip 첨부 → "zip 안 01_에이전트_프롬프트.md 대로, 시험은 하나씩". 도구 원본은 claude.ai 프로젝트 "깃랩 웹페이지 관리" 문서(구글드라이브의 `.skill` 에는 SKILL.md 만 있음) — 원본이 바뀌면 북마클릿 `G:\내 드라이브\my-skills-개인자료\북마클릿\claude_프로젝트파일_받기.txt` 로 다시 받아 사본을 갱신한다. 구글드라이브 커넥터는 파일을 작업 공간에 넣어 주지 않고, hwpx 스킬은 만들기용이라 필요 없다. 문항 모양은 **한글로 만든 PDF**(품질 가장 좋음)로 보게 한다.
- **지켜보기(2026-12-02 교사 사용)**: 맡긴 대화는 `util-chrome-profiles` 현황판으로 본다 — '내가 할 일'의 `❓ 답 필요` 가 에이전트가 확인용 시험지를 보내고 교사 OK 를 기다리는 때. 카드 ✎ 로 대화 제목을 붙여 둔다 — **이름 규칙(교사 결정 2026-12-02, 12-03 바꿈)**: 대화 하나 = 시험 하나, 이름은 `수행평가 <시험id> <과목>`(`00_현황.md` '맡기기' 표 그대로) — 시험 id 가 들어가야 현황판 맡김표·저장소 작업표와 맞춰 볼 수 있다. 현황판 그룹에 `저장소 작업표 연결…`(HomePage)·`맡김표 항목…`(시험 id 들)을 해 두면 ❗ 안 맡은 시험·⚠ 두 번 맡은 시험이 '내가 할 일'에 뜬다(util-chrome-profiles ISSUE-046). 번호('세 번째')로 시키지 않는다. Claude Code 는 `python skills/util-chrome-profiles/dashboard.py state` 로 카드를 보고 `rename <key> <hwnd> <제목>` 으로 붙일 수 있다(대화 내용을 저장소·메모리에 옮기지 않기). 같은 대화에서 채점(학생 답·이름)까지 하게 되면 그 그룹의 '대화 요약 제목 허용(Gemini로 보냄)' 은 켜지 않는다. 사용량 ⏸ 로 멈추면 '일시 중지 닫기 → 풀린 뒤 이어서'.
- 평가지를 고를 때 **PDF 를 눈으로 본다** — hwp 에서 뽑은 글에는 단위·수식(kg, t, ÷ 등)이 빠져 내용을 잘못 볼 수 있다(2026-2: 't·kg' 수행평가지를 'kg·g' 기준 항목에 붙일 뻔함). 꾸러미를 만든 뒤 `pdf/` 를 한 번씩 연다.
- 대상: 건너뛰지 않은 항목 중 단원평가·교사 결과가 모자란 것. 평가계획.json 의 `materials`(확인한 평가지)와 `html_test`(시험 id)를 따른다 — 먼저 평가지를 `find_materials.py text` 로 확인해 맞는 것만 남긴다.
- 갈래: **새로 만들기**(프롬프트와 폴더를 HomePage `unit-test-html-builder-light` 에이전트에게) / **이미 있는 HTML**(학생 응시만) / **실기**(음악·미술 등 — 관찰 결과를 단계배정표에, 감상 부분만 HTML 가능).
- 시험 id 규칙 `<과목>-<학년>-<학기>-<단원>-perf`(예: `math-3-2-5-perf`, 매체 단원은 `kor-3-2-media-perf`), 모든 문항 `topic` = 평가 요소 문장. 채점자가 `unit_test_topic_results.level` 에 단계를 적으면 `plan.py draft` 가 그 단계를 쓴다(교사가 `level_override` 로 고치면 그것).
- **한글 변환**: hwp→hwpx 는 한글(COM)로 하는데, 자동화 보안 모듈이 등록돼 있지 않으면 한글이 파일마다 '접근 허용' 창을 띄운다. 그래서 등록이 없으면 변환을 건너뛴다(hwp+글만). 등록돼 있으면 한글을 한 번만 숨겨 띄워 pdf·hwpx 를 모두 만든다(2026-12-02 교사가 이 PC 에 등록함 — 11개 파일 창 없이 성공). 창 없이 변환하려면 교사가 직접 한 번 등록한다(한컴 공식 `FilePathCheckerModuleExample.dll` — 교사 OneDrive `25. 프로그램\hwp2pdf_v2.11\` 에 있음): 레지스트리 `HKCU\Software\HNC\HwpAutomation\Modules` 에 문자열 값 `FilePathCheckerModule` = dll 경로. Claude 는 이 등록을 대신 하지 않는다(보안 확인을 끄는 설정이라 2026-12-02 권한 검사에서 막힘). hwp 를 **읽는 것**(`find_materials.py text`)은 한글 없이 olefile 로 하므로 창이 뜨지 않는다.

### 6. 점검·확인
```powershell
python check.py                 # 진행 현황 + 단계배정표 + 초안 3개 점검([확인] 수 포함) → 점검.md
python check.py review "<작업 폴더>\초안\교과평어.md"   # 확인표_교과평어.md: 학생마다 초안 + 근거 + 점검 결과
```
- 확인표를 보며 교사가 초안 파일을 고치고 `**번호. 이름** [확인]` 으로 표시한다. 확인할 것: 근거에 없는 내용, 단계와 문장 수준, 학생 바뀜·같은 글, 기재 금지.
- 글자 수(바이트) 한도, 글 안의 학생 이름, 사교육·교외 수상·가정 형편·진단명 같은 낱말, 명사형 종결(~함/~임/~음), 학생끼리 거의 같은 글, 빠진 학생, `(추정)`·`○○` 남은 표시. 걸린 것을 고치고 다시 점검한다. 낱말 목록은 기재요령을 대신하지 않는다.
- **입력 마감 뒤 최종 대조**(2026-12-22 — 교차 점검을 담임끼리 하게 된 학교): `neis_grading.py read comments`·`read levels`·`read behavior`·`read creative`(각각 `open` 먼저) → `python check.py final` → `최종대조.md`(과목·영역별 빈칸, 나이스 글 그대로의 점검 규칙 — 전담 과목 글 포함, [확인]된 초안과 다른 칸, 단계배정과 다른 성취수준). 그다음 학교 자체 점검표 항목(임원 재임기간 형식, 전입생 이전 학교 자료, 시수 편차 0, 출결 특기사항) → 나이스 [학생부] 자료반영 → 자료검증 → 맞춤법검사(화면: docs/knowhow/neis.md §7).

### 7. 나이스 입력 (교사 확인 필수)
교사가 9222 Chrome(`skills/admin-neis-bot/launch_chrome.bat`)에서 나이스에 로그인하고 해당 화면을 열어 학년도·학기·반을 맞춰 [조회]해 둔다.
```powershell
python neis_grading.py attendance                              # (0단계) 출결 대조 — 성적보다 먼저
python neis_grading.py status                                  # 어느 탭에 어떤 성적 화면이 열렸는지, 조회 조건
python neis_grading.py read comments                           # 지금 나이스 값을 받아 둠(백업·대조, md 로도 저장)
python neis_grading.py levels   --in "<작업 폴더>\단계배정표.md"        # 미리보기: 바뀔 칸만 번호로
python neis_grading.py comments --in "<작업 폴더>\초안\교과평어.md" --show
python neis_grading.py behavior --in "<작업 폴더>\초안\행동특성.md"
python neis_grading.py creative --in "<작업 폴더>\초안\창체.md"
python neis_grading.py bulk                                   # [교과학습발달상황] {일괄저장} 미리보기(학생별 '2학기'만) → --apply
python neis_grading.py cumulative [--in "<작업 폴더>\초안\누가기록.md" --show] [--nos 1]   # 누가기록: --in 없으면 읽기, 처음 저장은 한 명(--nos)부터
# 교사가 미리보기를 보고 "넣어"라고 한 뒤에만:
python neis_grading.py comments --in … --apply --confirm APPLY_NEIS
# 창체 곁가지(동아리 봉사·학교스포츠클럽) — neis_club.py, 같은 --apply --confirm 규칙
python neis_club.py read [--club "줄넘기(3-2)"]                         # 부서배정·동아리 날 누가기록(봉사)·스포츠클럽 활동 읽기
python neis_club.py read-ce [--kinds 자율 진로]                          # 자율·자치/진로 누가기록 날짜별 — 학기별 0건 학생(읽기만)
python neis_club.py read-weekly                                         # 주간학습안내의 학기 창체 교시 내용 → 참고/주간학습_창체.json(누가기록 근거)
python neis_club.py ce-write --kind 자율 --in "<작업 폴더>\초안\자율누가기록.md"   # 미리보기(결석·이미 있는 글) → [확인] 학생만 --apply
python neis_club.py assign --nos 19                                     # 전입생을 우리 반 동아리 부서에
python neis_club.py volunteer --date 2027-01-04 --hours 1 --text "봉사활동 소양교육"   # 동아리 누가기록 일괄등록 + 봉사활동실적
python neis_club.py sports-member --club "줄넘기(3-2)" --nos 18          # 늦게 전입한 학생을 클럽 회원으로
python neis_club.py sports-add --club "줄넘기(3-2)" --nos 18 [--one]     # 클럽 활동마다 참가자로(그 학생 결석일은 건너뜀)
python neis_club.py sports-import --nos 1-18                            # 창체 {스포츠클럽정보가져오기}(전입생 이전 학교 글은 빼고)
```
- **누가기록 횟수(학교 학업성적관리규정, 2026-12-17 연구부 안내)**: 자율·자치·동아리 학기당 각 1회 이상, 진로 연 1회 이상, 행동특성 학기당 2회. 종합일람표에는 안 나오므로 방학 전까지 하면 된다. 확인: 행발은 `neis_grading.py cumulative`, 동아리는 `neis_club.py read`, 자율·진로는 `read-ce`.
- **동아리 봉사(학교 교육과정 편성운영 계획)**: 동아리 안에 봉사 학기별 2시간 — 1시간은 '봉사활동 소양교육', 1시간은 동아리 특색 봉사(독서동아리 예: 서가 정리(학급문고 정리)·책 읽어주기·독서 캠페인·도서 기증). 날짜는 시간표상 동아리 날(`read` 로 봄)에서 고르고, 1학기에 나이스에 넣은 모양(날짜·1시간·장소 '(학교)…')을 그대로 따른다. 학년 교육계획서를 찾지 말고 교육과정 계획 PDF(`Downloads\공문`)의 동아리 칸을 본다.
- **스포츠클럽**: 담임마다 반 클럽 하나(지도교사). 활동 내역은 대개 학기 중에 이미 들어가 있다 — 학기말엔 늦게 전입한 학생이 회원·참가자에서 빠졌는지와 창체 가져오기만 본다. 활동 뒤 전입생(전입일이 마지막 활동보다 늦음)은 넣지 않는다.
- 저장할 때마다 그 화면의 지금 값을 `나이스_백업/` 에 먼저 저장하고, 저장 뒤 데이터셋을 다시 읽어 넣은 값과 같은지 확인한다(✅/❌).
- 과목을 나눠 넣을 때는 `--subjects 국어 수학`.
- **전입생 이전 학교 자료**(2026-12-04): `python neis_grading.py open comments` → `prev --no <번호>`(1학기 학기말종합의견, 과목마다 이름 칸 클릭 팝업 → 그 과목 줄만 체크 → 가져오기 → 저장 → 재조회 확인), `open report` → `prev-report --no <번호>`(교과학습발달상황 [이전학교성적], 올해 학년 과목 줄). 둘 다 기본은 미리보기, 빈 칸에만 넣는다(팝업 [가져오기]가 기존 글 **뒤에 붙이는** 방식이라 두 번 하면 겹침).
- 같은 Chrome 의 다른 세션 탭이 알림창에 막혀 있으면 CDP 가 답하지 않는다 → 스크립트는 8초 안에 답 없는 탭을 건너뛰고, 업무포털 탭이 막혀 있으면 로그인된 나이스 주소로 전용 탭을 연다.
- 글 화면(comments·behavior·creative)은 `[확인]` 표시가 붙은 글만 넣고, 나머지는 번호와 함께 '건너뜀'으로 알린다.
- 다른 탭·다른 업무 창(출장·결석 등 병렬 작업)은 건드리지 않는다 — 스크립트는 그 성적 화면이 떠 있는 탭에만 붙는다. 창이 가려져도 되도록 focus emulation 을 켠다.
- 학기말종합의견을 다 넣은 뒤에는 나이스 [교과학습발달상황] {일괄저장}을 해야 학생부에 반영된다 → `python neis_grading.py bulk`(미리보기) → `--apply --confirm APPLY_NEIS`. 팝업을 학생별로 [조회]해 '2학기'만 체크(1학기는 1학기 말에 이미 일괄저장 — 연수물대로 1·2 둘 다 체크하면 1학기 글이 두 번)하고, 저장 뒤 다시 열어 줄마다 `1학기 글 + ' ' + 2학기 글` 인지 확인한다. 이미 2학기 글이 붙은 줄이 있으면 멈춘다(학생별 저장은 글 있는 모든 줄을 다시 써서 겹침) — 학기말종합의견을 고친 뒤 다시 할 때는 그 과목만 화면의 '과목별'로. 성취수준(교과평가)이 비어 있어도 일괄저장은 된다(2026-12-18).
- 입력이 끝나면 `read` 로 한 번 더 내려받아 초안과 같은지 교사와 확인하고, [학생부] 자료반영 → 자료검증 → 맞춤법 검사, 반마감은 교사가 화면에서 한다.

### 8. 마무리
- `python check.py` 로 현황을 남기고, 새로 알게 된 나이스 화면 특성·실패는 `ISSUES.md` 에 적는다(학생 정보 없이).

## 기록 남기기 — 내년의 재산 (교사 요청 2026-12-02)
작업한 날마다 Claude 가 남긴다. 학생 이름·평어 내용은 빼고, 선생님 코멘트·결정과 시행착오는 자세히.
- `docs/<학기>_진행기록.md` — 그날의 선생님 요청·코멘트(가능하면 말 그대로), 한 일, 시행착오(무엇이·왜·어떻게), 남은 일. 맨 위 '한눈에' 교훈은 계속 다듬는다. 다음 학기를 시작할 때 **지난 학기 진행기록부터 읽는다**.
- 나이스 화면 동작·함정·오류 문구는 **같은 커밋에서 [docs/knowhow/neis.md](../../docs/knowhow/neis.md) 해당 절**에 한두 줄로 적는다(경위는 관련 스킬 `ISSUES.md` 에). 그 밖의 노하우도 관련 기능에 옮겨 적는다: 나이스 화면·메뉴·탭 다루기의 경위 → `admin-neis-bot` ISSUES, 성적 화면 입력 → `classmanage-evaluate-to-neis`(예전 평가 입력 시도), 문장 기준 → `classmanage-student-eval-generator`, 단원평가 자료 → HomePage `unit-test-html-builder-light`, 진도·평가 차시 → `teacherlesson-assistant`(코드는 고치지 않음).
- 학생별 세부 메모·교사 판단은 작업 폴더(OneDrive `95. 개인\my-skills-data\classmanage-semester-grading\<학기>\`)에만.

## Claude 행동 규칙
- 학생 이름·평어·관찰 내용은 대화에 길게 옮기지 않는다. 보고는 번호·건수·과목 단위로 한다. 파일은 작업 폴더에만 쓴다.
- 나이스 저장(`--apply`)은 **그 실행마다** 교사의 명시적 허락을 받는다. 미리보기 결과(바뀔 칸 수·추정 칸 수)를 먼저 보여 준다.
- Supabase 는 읽기만 한다. class-manage 에 쓰거나 단원평가 채점을 바꾸는 일은 이 스킬이 하지 않는다.
- 근거가 없는 칸을 그럴듯하게 채우지 않는다. `확인필요`·`○○` 로 남겨 교사에게 묻는다.
- 학생 개인 자료를 외부 AI 사이트에 붙여 넣으라고 권하지 않는다.

## 나이스 화면 정보 (2026-06 1학기 실측 + 이번 정리)
| 화면 | 앱 ID | 데이터셋 · 칸 | 저장 |
|---|---|---|---|
| 교과평가 > 성취기준별 평가 | `edu/sw/els/scr/es/els_scres00_m00` | 과목 `udcSbjt`(안의 `cmbUdcAuth`·`dsAuth`), 영역 `cmbRelm01`, 성취기준 `cmbSccesCtr`, 학생 `dsMain`(`stuFlnm`, `clsNo`, `evlCtrCd`/`evlCtrNm`/`evlCtrCn`), 단계 `dsEvlCn`(코드 `1 `·`2 `·`3 `, `99`=임의입력) | 성취기준마다 `btnSave` |
| 학기말종합의견(교과 평어) | `edu/sw/els/scr/es/els_scres10_m00` | 과목 `udcSbjt`, `dsMain.gnrlzOpiCn` | 과목마다 |
| 행동특성및종합의견 | `edu/sw/els/sdl/bg/els_sdlbg00_m00` | `dsScrgRec.gnrlzOpiCn` | 한 번 |
| 창의적체험활동(학생부자료기록) | `edu/sw/els/sdl/ce/els_sdlce06_m00` | `dsScrgRec.speclActSpablMteCn`, 영역 `actScCd` 20=자율·자치+동아리, 14=진로 | 한 번 |
| (교과학습발달상황 학생별) | `els_scres20_m00` | `dsGnrlzOpinListByYear` — 같은 글을 학생별로 보는 화면, 이 스킬은 scres10 으로 넣음 | |
| 행동특성 누가기록 | `els_sdlbg00_m01`(행동특성 화면 `tabFolder` '누가기록' 탭) | 학생 `dsStu`, 기록 `dsGicRecStu`(`ghvrDevEnfcYmd`·`ghvrDevCn`) — `cumulative` | `btnAdd` → 학생마다 `btnSaveStu`. 확인창 없이 '저장되었습니다'. 결석일이면 '확인이 필요합니다 … 그래도 저장하시겠습니까?' → 취소 |
| 출결관리 > 일일출결관리 (메뉴 `AMELS40057`, 안에 `m02`) | `edu/sw/els/srg/aa/els_srgaa01_m02` | 월 `cmbMm` → `btnSelect`, 학생 `dsSelectMonthAtted`(`chgClsNo`, `chulgyul1~31` 기호, `totsubilsu`, `magamIlsu`), 일마감 `dsSelectdayFinYnd`, 학사일정 `dsSelectmonthEventd`(`ddcDdScCd` 0=수업 행사), 월 마감 `dmFinInfo.atteFinYn` | 모드 `rdbAtteScCd`(00 일일출결 팝업 / 99 연속입력), 종류 `rdbAllChk`(01 질병·02 미인정·03 기타·04 출석인정), 99 모드는 칸 클릭 = 저장(다시 클릭 = 삭제). {비고등록} p05, {마감} p03 |
| 결석신고서관리 / 교외체험학습신청서관리 / 지각·조퇴·결과신고서관리 | `edu/sa/eds/eaa/ae/eds_eaaae03_m01` / `…01_m01` / `…06_m01` | `dsStdntListForAbe`(`abeDclrScNm`, `abeBgngDt`, `atrzStsNm`) / `dsStdntListForAply`(`experLrnScNm`, `experLrnBgngDt`) | 읽기만. **이 화면들을 연 뒤에는 이미 열린 출결관리 [조회]가 '자료권한이 존재하지 않습니다'** → 출결관리 탭을 닫고 다시 연다(`mdiCn.removeTabItem`) |

- 콤보는 `selectItemByValue(값, true)` — 두 번째 인자 `true` 가 있어야 아래 콤보가 갱신된다. 콤보 값 확인은 `getSelectionFirst().label`.
- 데이터셋에 `setValue` → `grdMain.redraw()` → `btnSave.click()` → 공통 확인창(`app/cmn/confirm`·`app/cmn/alert`, 숨은 옛 인스턴스가 쌓일 수 있어 모두 훑음)에 **글('저장하시겠습니까?')이 보인 뒤** '확인' → 완료 알림 뒤 몇 초 기다렸다가 **다시 [조회]한 서버 값으로** 저장을 확인한다. `ds.isModified() === false` 는 저장의 증거가 아니다(ISSUE-006 — 예전 이 줄의 규칙이 틀렸었음). 1학기에는 저장 처리 중 재조회+revert 로 값이 날아간 적이 있다.
- 이름 칸은 `홍길동(전입학)` 처럼 붙어 나오므로 괄호를 떼고 맞춘다. 특수학급 학생은 화면에서 한 번 눌러야 상세가 뜨는 경우가 있다.
- 미응시는 나이스에 따로 코드가 없어 빈칸으로 둔다.
- 가정에서 EVPN 으로 접속하면 바깥 인터넷이 끊긴다 — `pip install` 은 EVPN 전에. 이 스크립트는 Selenium 드라이버를 받지 않으므로 1학기의 드라이버 미리 받기는 필요 없다.

## 문서
- [docs/2026-2_진행기록.md](docs/2026-2_진행기록.md) — 2026-2 진행 과정·선생님 코멘트·시행착오(다음 학기에 먼저 읽기)
- [references/writing-guide.md](references/writing-guide.md) — 교과 평어·행동특성·창체 쓰는 법
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 진행 중인 일
