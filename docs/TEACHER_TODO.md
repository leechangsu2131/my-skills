# 교사 PC 에서 할 일 모음

작업자(AI)가 코드로는 끝냈지만 **교사 PC(실제 마이크·크롬·나이스·시트)에서만 확인할 수 있는 것**을 한곳에 모았다.
확인하면 `[x]` 로 바꾸고, 안 되면 그 줄 아래에 증상을 한 줄 적는다(작업자가 그 스킬 `ISSUES.md` 로 옮겨 고친다).
맨 위부터 하면 앞 단계가 뒷 단계의 바탕이 된다. (2026-11-29 정리, 작성: claude-web-한멜 — 새 항목은 작업자가 PR 로 여기에 한 줄 더한다)

> 자세한 칸별 점검표는 `skills/teacherlesson-assistant/docs/checklist-manual.md`(D·R·V 번호)에 있다. 여기는 "무엇을 어디서 하는가"만 적는다.
> 줄 앞 표시: 🤖 PC 가 대신 확인 · 👀 로그인만 해 주시면 됨 · 🙋 선생님만 (`docs/WORKER_GUIDE.md` 4-2).

## 1. 수업 비서 — 하루 녹음·영상 (한 번에 이어서 하면 편함)
- [ ] **R-1~R-10** 하루 녹음(`python day_recorder.py list / start / status / stop`): 마이크 이름이 보이는지, 조각(mp3)이 쌓이는지, 창을 닫아도 계속되는지, 마이크 뺐다 꽂기·자정 넘김·PC 잠들었다 깸·갑자기 껐다 켬. R-10 은 `start` 할 때 스피커 기록도 같이 켜지는지(`pip install soundcard` 먼저). — 점검표 R 절
- [ ] **V-1~V-9** 스피커 소리 크기 기록(`python speaker_level.py start`): 영상을 틀면 구간이 잡히는지, 이어폰·스피커를 바꿔도 되는지, 껐다 켜도 두 개가 안 돌아가는지. 전에 켜 둔 것이 있으면 `speaker_level.py stop` 한 뒤 최신 코드를 받는다. — 점검표 V 절
- [ ] **V-10** 영상을 3분 틀고 수업 녹음·메모를 남긴 날 `python day_split.py --date <그날>` → `python transcribe.py --date <그날> --skip-video`: 나누기 표에 "PC 영상 재생" 시각이 뜨고, 영상 대사가 분석(말 줄 수·물음표)에서 빠지는지. 교사 말은 남는지도 본다.
- [ ] 쉬는 시간·점심 녹음 지울 후보(T118, PR #243): 수업 비서 화면의 지울 후보 칸에 7일 넘은 쉬는 시간이 뜨는지, '보관'이 되는지, 지우기 확인창에서 **확인한 구간만** 지워지고 수업·방과 후 녹음은 그대로인지(먼저 하루 녹음이 7일 이상 쌓여야 함).
- [ ] 하루 녹음한 날 `day_split.py` 표가 실제 시간표와 맞는지(PR #205).
- [ ] 방과 후 녹음 → 하루 기록(T119): 수업 비서 폴더에서 `python day_split.py --date <그날>` 다음 `python day_to_intake.py --date <그날>` → `내 문서\my-skills-data\personal-daily-intake\inbox\` 의 그날 파일에 `## 방과 후 녹음` 절이 생기고, 두 번 돌려도 같은 말이 두 번 안 들어가면 정상. **`python intake.py apply` 전에 파일을 열어 학생 말·이름이 있는지 확인**(apply 하면 글 전체가 볼트 daily 로 감 — 볼트가 어디로 백업되는지도 확인). (PR #247)

## 2. 수업 비서 — 화면·음성
- [ ] T79 / ISSUE-033: 실제 Supabase 진도표가 있는 날에 안 쓰는 과목으로 따라잡기 한 번 실행 → 뒤 차시가 다음 슬롯으로 한 칸씩 밀리고 앞 차시가 완료되는지 확인.
- [ ] 💬 학생 대응 멘트(T106): 문장 모음을 읽어 보고 **교사 말투에 맞는지** 고르기(교사만 할 수 있는 일). 상황 단추→대답→Enter 로 추가되는지.
- [x] 🤖 12-25 대신 확인함 15/15 (`feedback_click`) — 📣 신고·제안(수업 비서 ISSUE-새, 점검표 F-1~F-5): 위쪽 📣 단추·양쪽 `Shift` → `G` 로 창이 열리고, 🐞 신고·💡 제안을 보내면 데이터 폴더 `feedback\` 에 저장되고 `python feedback.py list` 에 보이는지 → 보이면 정상. 화면 사진은 넣기로 정함(12-25).
- [ ] 진짜 크롬 음성 인식이 교실 소리에서 명령을 알아듣는지, 녹음 중 동시에 써도 되는지(PR #190).
- [ ] 점검표 D-1~D-5, 특히 **D-5**: faster-whisper 로 실제 수업 녹음을 받아쓰기(PR #192).
- [ ] 학교 PC 에서 bat 로 켜서 세 창이 뜨는지(PR #195, ISSUE-034 ①).
- [ ] `.env` 에 학교·교육청 코드·좌표를 적고 켜서 **진짜 급식·날씨**가 나오는지(PR #181).
- [ ] 일정DB 시트 연결 + '빠른입력' 탭이 있을 때 한 줄이 실제로 들어가고, 다음 sync 뒤 일정에 나오는지, 화면을 가리지 않는지(PR #183·#206).
- [ ] 명단 표 찾기(ISSUE-038 ①): 수업 비서 폴더에서 `python supabase_schema_peek.py`(명단 표가 안 보이면 `--all`) → 표·열 **이름만** 나오면 정상. 그 이름만 작업자에게 알려 주기(행 데이터는 붙이지 않기). (PR #249)
- [ ] 👀 회의판: HomePage `meeting/` 에 `skills/admin-meeting-board/web/` 을 올린 뒤, 말로 고쳐 '되돌리기'가 뜬 상태에서 새로 고침 → 카드가 남아 있으면 정상(ISSUE-013).

## 3. 지도서
- [ ] 실제 지도서 한 단원으로 `python auto_split.py <PDF> --subject … --unit … ` 를 돌려 새로 생기는 `page_ranges.json` 의 시작·끝 쪽이 맞는지(Gemini 필요, PR #237).
- [ ] 쪽 머리에 차시 표시가 있는 지도서(아이스크림 수학)로 `auto_split.py` 를 돌려 "규칙으로 대신했습니다"가 뜨면 차시 경계가 맞는지 확인 → 시작 쪽이 지도서와 같으면 정상 (S8 teacherlesson-guide, claude-web-176)
- [ ] 3-1 국어 독서·매체 PDF 받아 두기, 실제 PDF 이름으로 이름 읽는 규칙 확인(PR #213).
- [ ] gemini 화면에서 북마클릿을 눌러 정리본이 내려받아지는지, 단추 글자가 어떻게 섞이는지(PR #214).
- [ ] 다시 분할할 때 예전 조각이 `교체된_분할/` 로 옮겨지는지, 3-1 지도서 PDF 가 없으면 빈 칸이 나오는지(teacherlesson-guide ISSUE-003).
- [ ] 국어 지도서 한 단원으로 `auto_split.py` 를 돌려(Gemini 가 실패하거나 `--reuse-analysis` 에 틀린 분석을 두고) "규칙으로 대신했습니다"가 뜨며 `page_ranges.json` 의 쪽이 실제 차시와 맞으면 정상 — `3~4차시 / 14차시` 표시가 있는 단원, 매체 단원 둘 다 (S8 teacherlesson-guide)
- [ ] 학기말 성적처리 폴더에서 `python scripts/find_materials.py find --subject 사회 --sem 2` → `D:\지도서\사회 3-2` 파일이 '[지도서 폴더]' 아래 나오면 정상 (S8 classmanage-semester-grading)
- [ ] 👀 쪽 범위를 만든 단원 하나로 `python mapper\update_sheet_page_ranges.py --ranges … --subject … --unit …`(미리보기) → 시트 행 번호와 '전 → 후' 쪽이 지도서와 맞으면 `--apply` → 그 행의 세 칸만 바뀌면 정상 (S8 teacherlesson-guide, claude-web-178)

## 4. 나이스·NotebookLM
- [ ] admin-neis-bot: 학급시간표관리를 열고 `python neis_collect_semester_timetable.py --hours-only` → 화면의 편차 줄과 같게 나오면 정상(ISSUE-014). 다음 출장 때 `--apply` 로 승인요청 단추가 눌리고 기안창이 뜨는지, 상신 전 결재선·부재 확인(ISSUE-009 ②) (S8, claude-web-176)
- [ ] 나이스(teacherlesson-from-neis): 확장(v1.7.9)을 다시 불러온 뒤 옛 나이스 탭에서 **새로고침 안내**, 결재선 검증 경고·역할/순번 세부 확인(ISSUE-004·006; 자동 연장 업무포털 성공·14:07 접수·상신 2건 완료는 확인됨).
- [ ] 자동 연장(teacherlesson-from-neis ISSUE-009): 업무포털은 `마지막 연장 14:06` 성공 확인됨. 확장(v1.7.9)을 다시 불러오고 K-에듀파인 재로그인 뒤 5분 이하 연장(`mousedown`+`mouseup` 수정)과 NEIS 5분 이하 연장·별도 켜고 끄기만 확인.
- [x] teacherlesson-from-neis ISSUE-011·012 (PR #272): 2026-12-28 학교 PC 읽기 확인 — 팝업은 `.popup` 하나만 스크롤(`html`/`body` hidden 600px, `.popup` auto 758/600), K-에듀파인은 숨은 빈 타이머를 제외하고 보이는 타이머만 읽음. (K-에듀파인 연장 클릭 자체 무반응 버그는 ISSUE-009 v1.7.9 로 별도 수정)
- [ ] util-notebooklm: 실제 PDF 두 개로 `find`·`verify` 가 되는지(ISSUE-003). 다른 스킬 문서에 "먼저 find" 한 줄 연결은 묶음 밖이라 보류(ISSUE-004).
- [ ] 크롬 프로필 설정 공유(S8): 두 PC에서 앱을 차례로 열어 `config.json`·`pauses.json` 경로가 같은 OneDrive 폴더인지, 기존 그룹·다시 쓸 시각이 양쪽에 보이는지 확인. PC별 기존 항목이 한 번 합쳐지고, 공유 파일에서 지운 항목이 다시 살아나지 않는지 확인.
- [ ] util-chrome-profiles ISSUE-027 (PR #260): 프로필 오른쪽 클릭으로 Codex·Antigravity `사용 불가 (×)`와 `모든 탭 보존`을 설정한 뒤 앱을 다시 켜도 설정이 남는지 확인. 시험 프로필 몇 개로 프로젝트 최근 대화 시작 모드를 실행해 탭 보존 프로필은 그대로이고 다른 탭만 닫히는지 확인.
- [ ] util-chrome-profiles ISSUE-026: Claude 창 여러 개를 열고 한 창에서 검색·입력 중에 1~2분 둔다. 자동 감시가 다른 창을 앞으로 가져오거나 선택 탭을 바꾸지 않는지 확인. 비활성 Claude 탭 상태를 읽으려면 수동으로 Claude 탭 전환을 실행한 뒤 확인.
- [ ] util-chrome-profiles ISSUE-026·029: 로컬 앱에서 `백그라운드 Claude 탭 읽기`와 `'계속'·'다시 시도' 백그라운드 자동 클릭`을 켜고, 앞 창을 사용하면서 뒤쪽 Claude 탭 읽기·클릭과 포커스 유지 여부를 확인. 메인 `탭 정리 ▾`는 프로필을 선택한 상태에서도 모든 열린 프로필 창을 대상으로 하는지 확인. 사용 중인 맨 앞 창과 `모든 탭 보존` 설정은 건너뛰어야 함.
- [ ] util-chrome-profiles ISSUE-028: 전용 로컬 worktree의 `skills/util-chrome-profiles/실행.bat`로 앱을 켜고 `앱 시작 때 Claude 프로필 창 열기`를 켠 뒤 다시 시작한다. Claude 사용 기록이 있는 닫힌 프로필만 차례로 열리는지, 이미 열린 창·대기·스캔 제외 프로필은 건너뛰는지, 새 창이 앞으로 오는 동작이 감당 가능한지 확인.
- [ ] util-chrome-profiles ISSUE-054: 매니저를 다시 켜고 `현황판 열기` → 🚫 제외 계정 창에 새 탭으로 뜨는지. ❓ 카드 글칸에 답을 써 [보내기] → 그 대화에 들어가고 현황판으로 돌아오는지. 투자 그룹에 invest-sheet 저장소를 연결한 뒤 Claude 답의 `python scripts/….py` 가 카드 🧰 줄에 잡히는지, [실행…] 확인 창·결과 붙여 보내기.
- [ ] util-chrome-profiles ISSUE-032: 로컬 앱을 다시 켜고 계정 우클릭에서 코덱스 수치 0·100과 날짜가 함께 보이는지 확인. 계정별 대화 목록 2개를 만들고, 대화 이름 직접 추가·열린 Claude 프로젝트에서 가져오기·저장 후 재실행해도 유지되는지 확인.

## 5. 교사만 정할 수 있는 것
- [ ] 맡기기(util-ai-delegate): 다음에 사용량이 막히면 그 계정이 '막힘'으로 표시되는지 보기 — '실행 실패'로만 뜨면 `runs\` 기록 끝부분을 작업자에게 (PR #281)
- [ ] `docs/TASKS.md` 의 완료된 일(T57·T113·T117 등)을 '완료'로 바꾸기(오케스트레이터 일).
- [ ] 공개 저장소 기록에 남은 출판사 지도서 분할 PDF 를 지울지(기록 다시 쓰기+강제 푸시, teacherlesson-guide ISSUE-002).
- [ ] 보류 중인 `S5-repo-root-requests` 브랜치(시험 파일 충돌) 처리 방법.
- [ ] teacherlesson-schedule S4 병합 전 백업: 교사 PC 저장소의 `skills/teacherlesson-schedule/activity_log.json` 을 별도 위치에 복사. 병합하면 추적 중인 이 파일이 삭제됨.

## 6. 개인 하루 기록
- [ ] 👀 일기 저장 바꿈(ISSUE-012): 교사 PC 에서 `git pull` → 감정이 드러나는 일기를 말한 하루 기록 1건 저장 → 볼트 `daily/` 그날 파일에 `감정: [이모지]` 가 있고 Notion 일기에 새 행이 없으면 정상. 볼트 폴더 `git remote -v` 가 옛 `changsu4231` 이면 `git remote set-url origin https://gitlab.com/home-group5760246/obsidian-vault.git`
- [ ] personal-daily-intake ISSUE-006: `python intake.py bookmarklet` 로 새 북마클릿을 만들고 즐겨찾기 URL 을 갱신한 뒤, Gemini 화면에서 눌러 정리본 날짜가 JSON·하루기록 파일명에 반영되는지 확인.
- [ ] 👀 자동 실행 고침(PR #360, personal-daily-intake ISSUE-015~020): 합쳐진 뒤 교사 PC 에서 `git pull` → 다음 하루 기록(녹음 또는 제미나이 예약) 1건에서 시트에 할 일이 들어가고 `내 문서\my-skills-data\personal-daily-intake\route_todo` 에 남은 md 가 없으면 정상. md 가 남아 있으면 그 파일과 `personal-daily-intake\log.txt`(예약 실행 기록)의 ❌ 줄을 총괄에게(날짜가 틀린 것은 그 md 를 고치면 다음 실행 때 들어감).

## 7. 학교 시설·기물 관리 (admin-school-facility)
- [ ] 반납 알림·대여 통계(PR #276): 실제 Apps Script 에 `Code.gs`·`Index.html` 을 반영한 뒤, 웹앱을 열었을 때 \"내일 반납·오늘 반납·기한 지남\" 배너가 뜨는지, 관리자 화면(🛠)의 '📊 통계'가 열리는지 확인. 시트 `대여통계` 에 숫자가 나오는지도 본다.
- [ ] (선택) 반납 알림 메일(PR #276): 설정 시트 L열에 교직원 이메일을 적고 Apps Script 트리거에 `sendDueReminders` 를 매일 아침으로 설정한 뒤, 시험 발송 1통이 오는지 확인. 메일은 실제 발송이니 교사가 직접. 이메일은 시트에만 두고 저장소에는 올리지 않는다.
- [ ] 물품 사진·보관 자리(PR #300): 시트 **사본**에서 `Code.gs`·`Index.html` 을 바꾸고 `setupPhotos` 를 한 번 실행(드라이브 권한 승인) → 기물대장 맨 뒤에 5칸이 생기고 기존 칸은 그대로인지, 폰에서 `?mode=items` 로 열어 사진 2~3장을 넣은 뒤 이름·초성으로 찾아지는지 확인. 순서는 `skills/admin-school-facility/references/photo-location.md`.

## 8. 작업반장 (util-worker-foreman)
- [ ] 작업반장 폴더에서 `python foreman.py send --dry-run` → 작업자마다 한 줄만 나오고, 이미 보낸 글(짧은 글 3시간·긴 글 7일)은 "이미 보냈음"으로 걸러지면 정상(아무것도 보내지 않음) (PR #279)

## 9. 그림책 리더 (personal-storybook-reader)
- [ ] 🙋 교사 PC 의 Claude Code(총괄)에게 "그림책 0.5.2 설치해" — PR #320 이 합쳐진 뒤, 설치 파일을 새로 만들고(`assembleDebug`, references/app.md) `phone.py install` → 평소처럼 읽어 주다가 ⚙ 를 짧게 눌러 [넘김]을 누르면 "넘김을 …" 글이 뜨고, `phone.py log` 에 `넘김 고침:` 이 보이면 정상. 따로 시험할 것은 없음. (S8 그림책 리더 PR)
- [ ] 🙋 교사 PC 의 Claude Code(총괄)에게 "그림책 0.6.0 설치해" — PR #340 이 합쳐진 뒤 설치 파일을 새로 만들고(`assembleDebug`, references/app.md) `phone.py install`(위 0.5.2 줄과 ⚙ 1초 줄 PR #325 는 이것으로 대신). 그 뒤 ⚙ 는 **왼쪽으로 밀어야** [고치며 읽기]·[어른 화면] 이 뜨고(12-29 결정), 표지를 찍으면 귀퉁이 점 네 개가 뜸. 따로 시험할 것은 없음 (PR #340)
- [ ] 👀 쓰시다가 표지가 여전히 안 잘리거나 비뚤면 말씀만 하기 — 총괄이 `phone.py log` 를 보고, 찍은 원본을 PC 로 가져오기(`phone.py shots`) 전에는 여쭘 (PR #340)
- [ ] 🙋 교사 PC 의 Claude Code(총괄)에게 "그림책 0.6.1 설치해" — PR #377 이 합쳐진 뒤 설치 파일을 새로 만들고(`assembleDebug`, references/app.md) `phone.py install`(위 0.6.0 줄은 이것으로 대신). 그 뒤 [고치며 읽기]에서 [◀ 5초 뒤로]를 눌러 조금 앞부터 다시 들리고 단추 이름이 [넘어감]이면 정상 (PR #377)

## 10. 투자 확인 (personal-claim-check)
- [ ] 👀 PR #379 가 합쳐진 뒤: ① 책장 — `shelves.py build` → `shelves.py changed` 에 "뺄 것"이 나오면 NotebookLM 에서 그 소스를 빼고 `mark-uploaded` 에 함께 ② `open_reports.py get` 한 번(전에 지워진 "받음" 기록 채움) ③ 월마트 숫자를 이 도구로 뽑아 노트에 쓴 적 있으면 다시 뽑기(총매출로 바로잡음, 약 1% 차이)

## 11. 크롬 프로필 매니저 (util-chrome-profiles)
- [ ] 🤖 T315(ISSUE-299): 따로 시험하지 않으셔도 됩니다 — 평소 쓰신 기록을 `python skills/util-chrome-profiles/confirm_check.py --issue 299` 로 봅니다(됨: `끝난 대화 그대로 엶`·`일 멈춤` · 안 됨: `일 멈춤 — 응답 중지 못 누름`)
