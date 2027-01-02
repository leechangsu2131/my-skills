# 스킬 카탈로그

> 이 파일은 `python tools/build_catalog.py`로 자동 생성된다. 직접 고치지 말고 각 스킬의 `SKILL.md` 앞머리(`metadata`)를 고친 뒤 다시 실행한다.
> 생성일: 2027-01-02 · 스킬 80개

## 빠른 찾기

- [🏫 학교 행정](#학교-행정) — 14개
- [📝 학생 기록·평가](#학생-기록평가) — 12개
- [📚 수업·교사 도구](#수업교사-도구) — 11개
- [🌐 홈페이지](#홈페이지) — 1개
- [👤 개인·생활](#개인생활) — 24개
- [🛠️ 공통 유틸](#공통-유틸) — 18개

## 학교 행정

| 스킬 | 상태 | 버전 | 할 수 있는 일 | 문서 |
|---|---|---|---|---|
| `admin-buying-product` | ✅ 운영 | - | 온라인 서점 장바구니의 엑셀(권장) 또는 이미지에서 도서 정보를 읽어 학교 구입 목록 엑셀에 기록한다. 이미지 입력은 목록 확인 절차가 필요하다. | [SKILL](skills/admin-buying-product/SKILL.md) · [이슈](skills/admin-buying-product/ISSUES.md) |
| `admin-class-buy` | ✅ 운영 | - | 학급운영비 개산급 정산 행을 준비하고 영수증별 증빙 DOCX를 만든다. 규정·에듀파인 절차 참고 문서가 포함되어 있다. | [SKILL](skills/admin-class-buy/SKILL.md) · [이슈](skills/admin-class-buy/ISSUES.md) |
| `admin-edufine` | ✅ 운영 | - | K-에듀파인 물품 품의, 공문 기안, 결재/공람 대기 문서 확인과 관련한 RPA 및 웹 대시보드를 제공한다. | [SKILL](skills/admin-edufine/SKILL.md) · [이슈](skills/admin-edufine/ISSUES.md) 🔵5 · [README](skills/admin-edufine/README.md) |
| `admin-gbetalk` | ✅ 운영 | - | 지비톡(경북교육청 업무 메신저)에서 받은 쪽지를 날짜·발신자와 함께 로컬 Markdown으로 보관·요약하고, 보고 있는 쪽지를 단축키 하나로 카톡 아침 알림 일정DB에 한 줄로 남기며(quick_save.py), 보낸 쪽지에 "했어요" 회신이 오면 알려 주고 확인 한 번으로 다음 일을 Claude Code 에 맡기며(reply_watch.py), 지비톡 문자(SMS) 창을 9222 Chrome에서 열어 문자를 채우고 확인 후 발송한다. 첨부 있는 쪽지 보내기(send_note.py)와 대화방 읽기·받은 파일 저장·올리기(chat_room.py)도 마우스를 안 뺏고 하며, 채운 화면을 확인한 뒤에만 보낸다. | [SKILL](skills/admin-gbetalk/SKILL.md) · [이슈](skills/admin-gbetalk/ISSUES.md) 🔵5 · [노하우](skills/admin-gbetalk/KNOWHOW.md) · [README](skills/admin-gbetalk/README.md) |
| `admin-google-profile-picture` | 🔧 개발 | v0.1.0 | 학생별 Chrome 프로필을 만들고 Google 계정 프로필 사진을 설정한다. | [SKILL](skills/admin-google-profile-picture/SKILL.md) · [이슈](skills/admin-google-profile-picture/ISSUES.md) |
| `admin-hitalk-sender` | ✅ 운영 | - | Google Sheets 명단과 템플릿으로 학생·학부모별 HiTalk 메시지를 작성한다. 미리보기·리허설 후 발송할 수 있다. | [SKILL](skills/admin-hitalk-sender/SKILL.md) · [이슈](skills/admin-hitalk-sender/ISSUES.md) 🔵1 |
| `admin-meeting-board` | 🔧 개발 | v0.2.0 | 폰이 회의를 듣고 말하는 대로 자막을 띄우면서 30초쯤마다 주장·근거·결정·할 일로 정리해 TV 에 보여 주는 웹페이지와 서버 함수. 결정·할 일은 진행자가 확인한 것만 나가고, 끝나면 정한 것과 할 일을 모아 보여 준다. | [SKILL](skills/admin-meeting-board/SKILL.md) · [이슈](skills/admin-meeting-board/ISSUES.md) 🔵4 · [노하우](skills/admin-meeting-board/KNOWHOW.md) |
| `admin-neis-bot` | ✅ 운영 | - | NEIS 체험학습·결석 서류, 출장·복무·연수, 창체 기록, 시간표 작업을 돕고 학기별 오후 복무 날짜와 시간을 조회한다. | [SKILL](skills/admin-neis-bot/SKILL.md) · [이슈](skills/admin-neis-bot/ISSUES.md) 🔵1 |
| `admin-s2b-buyer` | ✅ 운영 | - | S2B에서 전국 최저가 검색·상세 비교·견적서 담기/삭제·에듀파인 연계 엑셀 받기를 사용자 Chrome으로 하고, 에듀파인 품의(admin-edufine)로 넘긴다. 실제 계약·구매 확정은 하지 않는다. | [SKILL](skills/admin-s2b-buyer/SKILL.md) · [이슈](skills/admin-s2b-buyer/ISSUES.md) |
| `admin-school-budget` | 🔧 개발 | v0.1.0 | 올해 본예산 편성 내역 + 마지막 추경 요구서 + 차년도 연수자료(hwp)로 내 사업의 본예산 요구서 초안과 확인할 점을 만든다. | [SKILL](skills/admin-school-budget/SKILL.md) · [이슈](skills/admin-school-budget/ISSUES.md) 🔵1 |
| `admin-school-facility` | 🔧 개발 | 0.4.0 | 구글 시트로 학교 기물 대장·공간(특별실·강당 등) 교시별 사용 신청·기물 대여를 관리하고, 3D 건물 화면으로 현황을 보여 주는 Apps Script 웹앱을 만든다. 물품을 사진으로 찍어 넣고 이름·초성·자리(가구·칸)로 찾으며, 반납 알림(웹앱 배너·선택 메일)과 대여 통계도 있고, 카카오톡 챗봇(스쿨투두 채널 공유)으로 대여·반납·예약도 된다. | [SKILL](skills/admin-school-facility/SKILL.md) · [이슈](skills/admin-school-facility/ISSUES.md) 🔵3 · [노하우](skills/admin-school-facility/KNOWHOW.md) |
| `admin-teacher-evaluation` | 🔧 개발 | v0.1.0 | 학년말 교사 다면평가 서류(자기실적평가서·정량평가표 자기 점검)를 학교 기준안과 지난해 자기실적평가서로 작업자에게 맡겨 만들고, 빈칸은 나이스 등에서 찾아 채운다. | [SKILL](skills/admin-teacher-evaluation/SKILL.md) · [이슈](skills/admin-teacher-evaluation/ISSUES.md) 🔵1 |
| `admin-yearend-forms` | 🔧 개발 | v0.1.0 | 연말 교사 개인 서식(담임·업무 희망서 등 hwpx)을 나이스 인사기록(기본사항)에서 읽은 내 정보로 채우고, 나이스에 없거나 선생님이 정할 칸만 【 】로 남긴다. 학년말 학급 편성 엑셀(서식1·2)도 생년월일순 남녀별 ㄹ자로 채운다. | [SKILL](skills/admin-yearend-forms/SKILL.md) · [이슈](skills/admin-yearend-forms/ISSUES.md) 🔵1 |
| `school-todo-kakao` | ✅ 운영 | - | 학교 공용 일정 시트와 내가 직접 적은 할 일을 **내 일정DB 시트 한 곳**에 모으고, 평일 아침마다 그날 일정을 카카오톡 **나에게 보내기**로 알려 주는 작은 파이썬 프로그램입니다. | [SKILL](skills/school-todo-kakao/SKILL.md) · [이슈](skills/school-todo-kakao/ISSUES.md) 🔵3 · [README](skills/school-todo-kakao/README.md) |

## 학생 기록·평가

| 스킬 | 상태 | 버전 | 할 수 있는 일 | 문서 |
|---|---|---|---|---|
| `classmanage-evaluate-to-neis` | ✅ 운영 | - | Markdown 성취수준 배정표를 읽어 NEIS 입력 자료를 준비하고, 확인·시험 실행 뒤 입력 자동화를 수행한다. | [SKILL](skills/classmanage-evaluate-to-neis/SKILL.md) · [이슈](skills/classmanage-evaluate-to-neis/ISSUES.md) |
| `classmanage-exam-grader` | ✅ 운영 | - | 로컬 시험 채점 워크스테이션. 템플릿 정렬, 학생 PDF 묶음 처리, 교사 검토, 피드백 표시 PDF 생성을 지원한다. | [SKILL](skills/classmanage-exam-grader/SKILL.md) · [이슈](skills/classmanage-exam-grader/ISSUES.md) 🔵1 · [README](skills/classmanage-exam-grader/README.md) |
| `classmanage-exam-graderV2` | ✅ 운영 | - | 로컬 웹 도구로 시험지와 답안을 정렬하고 문항 영역/OCR/자동 채점을 거쳐 교사 검토 및 마킹 PDF를 만든다. | [SKILL](skills/classmanage-exam-graderV2/SKILL.md) · [이슈](skills/classmanage-exam-graderV2/ISSUES.md) · [README](skills/classmanage-exam-graderV2/README.md) |
| `classmanage-iscream-evaluate` | ✅ 운영 | - | Supabase의 학생 관찰 기록 및 평가 문장을 바탕으로 i-Scream 과목별 평가 페이지 입력을 자동화한다. | [SKILL](skills/classmanage-iscream-evaluate/SKILL.md) · [이슈](skills/classmanage-iscream-evaluate/ISSUES.md) |
| `classmanage-notion-sync` | ✅ 운영 | - | Notion 데이터베이스의 레코드와 속성을 Supabase 테이블로 옮긴다. | [SKILL](skills/classmanage-notion-sync/SKILL.md) · [이슈](skills/classmanage-notion-sync/ISSUES.md) |
| `classmanage-record-viewer` | ✅ 운영 | v0.1.0 | 여러 학생이 포함된 수업 기록을 학생별로 나눠 필터링해 보는 웹 앱이다. | [SKILL](skills/classmanage-record-viewer/SKILL.md) · [이슈](skills/classmanage-record-viewer/ISSUES.md) · [README](skills/classmanage-record-viewer/README.md) |
| `classmanage-semester-grading` | 🔧 개발 | v0.1.0 | 학기말 성적처리 종합 흐름 — 학교 평가계획·나이스 평가 항목을 기준으로 수행평가지·단원평가·관찰 기록·1학기 글을 학생별로 모아 성취수준·평어·행발·창체 초안을 만들고, 점검한 뒤 나이스에 넣는다. | [SKILL](skills/classmanage-semester-grading/SKILL.md) · [이슈](skills/classmanage-semester-grading/ISSUES.md) 🔵10 |
| `classmanage-student-classifier` | ✅ 운영 | - | 클로바노트·자유 메모·폼 응답에서 학생별 기록을 분류하고 날짜/과목/분야 등을 구조화해 Notion 입력용으로 만든다. | [SKILL](skills/classmanage-student-classifier/SKILL.md) · [이슈](skills/classmanage-student-classifier/ISSUES.md) |
| `classmanage-student-eval-generator` | ✅ 운영 | - | 학생 누적 기록을 바탕으로 학기말 교과 평가와 종합발달상황 문장을 생성한다. | [SKILL](skills/classmanage-student-eval-generator/SKILL.md) · [이슈](skills/classmanage-student-eval-generator/ISSUES.md) |
| `classmanage-student-photo-organizer` | ✅ 운영 | - | 학생 작품·활동 사진을 학생별 폴더로 분류하고 파일명을 정리한다. | [SKILL](skills/classmanage-student-photo-organizer/SKILL.md) · [이슈](skills/classmanage-student-photo-organizer/ISSUES.md) |
| `classmanage-supabase-export` | ✅ 운영 | - | Supabase의 다중 학생 기록을 학생별로 분리해 개인별 워크시트가 있는 Excel 파일로 내보낸다. | [SKILL](skills/classmanage-supabase-export/SKILL.md) · [이슈](skills/classmanage-supabase-export/ISSUES.md) |
| `photo-organizer` | ✅ 운영 | - | 활동 사진 폴더의 EXIF 제작 날짜를 인식해 폴더명에 날짜(또는 기간)를 붙이고, 중복 사진(MD5) 제거 및 자동 생성 파일명을 `활동명_YYYYMMDD_반_순번`으로 일괄 정리한다. | [SKILL](skills/photo-organizer/SKILL.md) · [이슈](skills/photo-organizer/ISSUES.md) |

## 수업·교사 도구

| 스킬 | 상태 | 버전 | 할 수 있는 일 | 문서 |
|---|---|---|---|---|
| `picture-book-library` | ✅ 운영 | - | 볼트의 책 카드와 원드라이브 수업 자료를 합쳐 책을 추천하고 검색 화면·색인·작업자용 자료 목록을 새로 만든다. | [SKILL](skills/picture-book-library/SKILL.md) · [이슈](skills/picture-book-library/ISSUES.md) 🔵1 |
| `teacher-3dprint` | 🔧 개발 | - | 수업 아이디어·물체·지형을 실제 출력 가능한 STL로 설계한다. 실측 지형, 기능 부품, 식품 몰드 참고 절차와 독도 지형 예제가 있다. STL 을 뱀부 P2S 용으로 슬라이싱해 USB 에 이름 붙여 저장한다. | [SKILL](skills/teacher-3dprint/SKILL.md) · [이슈](skills/teacher-3dprint/ISSUES.md) 🔵1 |
| `teacherlesson-aiep-courseware` | ✅ 운영 | - | 상위 공통 수업꾸러미의 AIEP 어댑터. 경북 AIEP의 성취기준, LCMS·파일/링크 배치, 공개 범위와 학습 순서를 반영해 꾸러미를 만들고 학습자 미리보기를 점검한다. | [SKILL](skills/teacherlesson-aiep-courseware/SKILL.md) · [이슈](skills/teacherlesson-aiep-courseware/ISSUES.md) · [README](skills/teacherlesson-aiep-courseware/README.md) |
| `teacherlesson-assistant` | 🔧 개발 | v0.1.0 | 진도표·지도서·출판사 사이트·녹음·메모를 묶은 교시별 수업 진행 화면과, 수업 뒤 메모를 정리해 다음 수업에 반영하는 Claude 작업 절차. | [SKILL](skills/teacherlesson-assistant/SKILL.md) · [이슈](skills/teacherlesson-assistant/ISSUES.md) 🔵27 · [노하우](skills/teacherlesson-assistant/KNOWHOW.md) · [README](skills/teacherlesson-assistant/README.md) |
| `teacherlesson-classtool-courseware` | ✅ 운영 | - | 클래스툴의 내 수업 보관함에서 수업자료를 설계하고, 링크·콘텐츠·OX·객관식·주관식·화이트보드 활동을 구성한다. 교사 자료실 공개와 학생 클래스 배포, 실시간 응답 흐름을 구분한다. | [SKILL](skills/teacherlesson-classtool-courseware/SKILL.md) · [이슈](skills/teacherlesson-classtool-courseware/ISSUES.md) |
| `teacherlesson-courseware-builder` | ✅ 운영 | - | 플랫폼 공통 수업 패키지와 자료를 설계하고, AIEP·클래스툴 등 사이트별 어댑터로 콘텐츠 배치, 학생 응답 방식, 공개/배포 범위를 구분해 제작한다. 새 플랫폼은 어댑터와 카탈로그 항목으로 확장한다. | [SKILL](skills/teacherlesson-courseware-builder/SKILL.md) · [이슈](skills/teacherlesson-courseware-builder/ISSUES.md) |
| `teacherlesson-from-neis` | ✅ 운영 | Chrome 확장 v1.7.9 | NEIS 수업내용과 학생 출결·신청 현황을 조회해 뷰어에 표시하고, 신청 내용을 확인해 선택한 결석신고서만 결석 구분과 Chrome에 저장한 유형별 결재선을 적용해 접수·승인요청한다. 최종 결재는 하지 않는다. | [SKILL](skills/teacherlesson-from-neis/SKILL.md) · [이슈](skills/teacherlesson-from-neis/ISSUES.md) 🔵3 · [README](skills/teacherlesson-from-neis/README.md) |
| `teacherlesson-guide` | ✅ 운영 | v1.0.0 | 출판사 지도서 PDF 받기 → 차시별 분할 → 진도표 행 생성·업로드를 한 스킬로 묶은 지도서 처리 흐름. (옛 guide-splitter·guide-mapper·수업 비서의 지도서 받기를 합침) | [SKILL](skills/teacherlesson-guide/SKILL.md) · [이슈](skills/teacherlesson-guide/ISSUES.md) 🔵1 |
| `teacherlesson-schedule` | ✅ 운영 | v1.0.0 | Google Sheets 기반 교사 수업 진도·수업 배치 관리와 자동 시간표 계획 기능을 다룬다. | [SKILL](skills/teacherlesson-schedule/SKILL.md) · [이슈](skills/teacherlesson-schedule/ISSUES.md) · [README](skills/teacherlesson-schedule/README.md) |
| `teacherlesson-update-app` | ✅ 운영 | v0.0.1 | 초등 교사를 위한 Update 앱의 프런트엔드 코드와 가이드라인이다. | [SKILL](skills/teacherlesson-update-app/SKILL.md) · [이슈](skills/teacherlesson-update-app/ISSUES.md) · [README](skills/teacherlesson-update-app/README.md) |
| `teacherlesson-workspace` | ✅ 운영 | v0.1.0 | Supabase 등 여러 교사 도구의 데이터를 모아 보여주는 교사용 대시보드/워크스페이스 앱이다. | [SKILL](skills/teacherlesson-workspace/SKILL.md) · [이슈](skills/teacherlesson-workspace/ISSUES.md) · [README](skills/teacherlesson-workspace/README.md) |

## 홈페이지

| 스킬 | 상태 | 버전 | 할 수 있는 일 | 문서 |
|---|---|---|---|---|
| `homepage-school-board` | ✅ 운영 | - | 학교 게시판 크롤링 → GitHub Actions → school.html 공지 탭 연동 | [SKILL](skills/homepage-school-board/SKILL.md) · [이슈](skills/homepage-school-board/ISSUES.md) |

## 개인·생활

| 스킬 | 상태 | 버전 | 할 수 있는 일 | 문서 |
|---|---|---|---|---|
| `personal-analyze-trade` | 📦 보관 | - | Google Sheets 투자 기록을 읽어 포트폴리오, 수익, 비중, 섹터, 매매 신호와 전략을 분석한다. 신규 매매 입력은 `personal-record-trade` 담당이다. | [SKILL](skills/personal-analyze-trade/SKILL.md) · [이슈](skills/personal-analyze-trade/ISSUES.md) |
| `personal-attach-files` | ✅ 운영 | - | 프로젝트의 핵심 코드/기획 파일을 모아 AI에 첨부하기 쉬운 임시 폴더로 준비한다. | [SKILL](skills/personal-attach-files/SKILL.md) · [이슈](skills/personal-attach-files/ISSUES.md) |
| `personal-carrot` | 🔧 개발 | - | Appium으로 Android 당근마켓 앱의 매물을 검색·수집해 Google Sheets에 기록한다. | [SKILL](skills/personal-carrot/SKILL.md) · [이슈](skills/personal-carrot/ISSUES.md) |
| `personal-chesley-morning-brief-main` | ✅ 운영 | - | 유튜브 '체슬리모닝브리프' 새 영상을 감지해 전체 스크립트를 Gemini Gems 웹 세션으로 구조화 요약하고 디스코드로 보낸다. | [SKILL](skills/personal-chesley-morning-brief-main/SKILL.md) · [이슈](skills/personal-chesley-morning-brief-main/ISSUES.md) · [README](skills/personal-chesley-morning-brief-main/README.md) |
| `personal-claim-check` | 🔧 개발 | v0.1.0 | 투자 영상·분석가의 말과 종목 이야기를 원자료로 확인한다. 자막·화면·가격·경제 자료를 받고 "이런 때 그 뒤에 어떻게 됐나"를 세며, 반중력·클로드 웹에 나눠 맡길 지시문이 들어 있다. | [SKILL](skills/personal-claim-check/SKILL.md) · [이슈](skills/personal-claim-check/ISSUES.md) 🔵2 · [노하우](skills/personal-claim-check/KNOWHOW.md) |
| `personal-daily-intake` | 🔧 개발 | v0.4.0 | 제미나이 스킬이 받아쓰고 나눈 하루 기록 md를 일정DB 시트·Notion 독서 DB·옵시디언(daily/, 00_Inbox, 10_NOTE/수업)에 표로 확인받고 한 번에 나눠 넣는다. 같은 것을 두 번 넣지 않는다. | [SKILL](skills/personal-daily-intake/SKILL.md) · [이슈](skills/personal-daily-intake/ISSUES.md) 🔵5 |
| `personal-diy-parts` | ✅ 운영 | v0.2.0 | 기판·어댑터·센서 사진을 읽어 부품·값·붙은 자리를 「DIY 재고」 시트에 넣고, 필요할 때 어느 기판 어디서 빼면 되는지 찾아 준다. | [SKILL](skills/personal-diy-parts/SKILL.md) · [이슈](skills/personal-diy-parts/ISSUES.md) |
| `personal-free-parents-app` | 🔧 개발 | - | 공동 육아 놀이터 앱 ‘같이 놀자’의 개발·디자인 통합 안내와 구현 메모를 담는다. | [SKILL](skills/personal-free-parents-app/SKILL.md) · [이슈](skills/personal-free-parents-app/ISSUES.md) 🔵2 · [README](skills/personal-free-parents-app/README.md) |
| `personal-knowledge-inbox` | 🔧 개발 | v0.10.0 | 드라이브 녹음함·카톡 받은 녹음을 전용 크롬으로 클로바 노트에 올려 받아쓴 글을 가져오고, Keep 북마클릿 파일과 함께 Gemini CLI로 요약 초안·승격 판정을 만들어 볼트 00_Inbox에 넣는다(매일 밤 자동, 비밀값 메모 제외). 하루 기록 녹음은 personal-daily-intake 로 넘겨 바로 나눠 넣는다(볼트 몫은 옵시디언 작업자). 거르기·옮기기는 인박스 정리에서. | [SKILL](skills/personal-knowledge-inbox/SKILL.md) · [이슈](skills/personal-knowledge-inbox/ISSUES.md) 🔵14 |
| `personal-library-search` | ✅ 운영 | - | Notion 도서 목록에서 ISBN/서점 정보를 찾고 경주시립도서관 소장 여부를 확인하며, 미소장 도서 희망도서 신청 흐름을 지원한다. | [SKILL](skills/personal-library-search/SKILL.md) · [이슈](skills/personal-library-search/ISSUES.md) · [README](skills/personal-library-search/README.md) |
| `personal-mp3-baby` | ✅ 운영 | - | 아기 잠자리동화 MP3를 한국어 타임코드 SRT로 전사해 이야기 구간을 찾아 넘길 수 있게 한다. | [SKILL](skills/personal-mp3-baby/SKILL.md) · [이슈](skills/personal-mp3-baby/ISSUES.md) |
| `personal-obsidansystem-main` | ✅ 운영 | v0.3.0 | Obsidian 볼트 메모를 운용지침에 맞게 분류·정리한다. 속성 일괄 수정 GUI, 볼트 묶음(md) 생성 → NotebookLM/Gemini 분석 → 추천표 검증·반영 파이프라인, NotebookLM 소스 추출 연계, Google Keep 메모 가져오기를 담았다. | [SKILL](skills/personal-obsidansystem-main/SKILL.md) · [이슈](skills/personal-obsidansystem-main/ISSUES.md) · [노하우](skills/personal-obsidansystem-main/KNOWHOW.md) |
| `personal-reading-book` | ✅ 운영 | - | 긴 문서를 로컬 우선으로 읽고 설명하는 Reading Tutor 프로젝트의 규칙과 정리 스크립트를 담는다. | [SKILL](skills/personal-reading-book/SKILL.md) · [이슈](skills/personal-reading-book/ISSUES.md) |
| `personal-record-trade` | 📦 보관 | - | 이전 Google Sheets 매매일지 입력 절차와 2_add_trade.py 사용법을 보관한다. 현재 신규 기록에는 사용하지 않는다. | [SKILL](skills/personal-record-trade/SKILL.md) · [이슈](skills/personal-record-trade/ISSUES.md) · [README](skills/personal-record-trade/README.md) |
| `personal-samguk-art` | 🔧 개발 | v0.1.0 | 삼국지 14·삼국지 전략판·삼국지 전기판·코에이 일러스트를 검색해 로컬 갤러리로 수집한다. | [SKILL](skills/personal-samguk-art/SKILL.md) · [이슈](skills/personal-samguk-art/ISSUES.md) |
| `personal-samguk-camp` | 🔧 개발 | v0.20.1 | 작업자 관리와 내 할 일을 삼국지 관리형 게임처럼 — 장수 뽑기·군영, 저장소 할 일을 성으로 보여 주는 천하 지도와 쉬운 말 미션(읽기만). | [SKILL](skills/personal-samguk-camp/SKILL.md) · [이슈](skills/personal-samguk-camp/ISSUES.md) |
| `personal-storybook-reader` | 🔧 개발 | v0.2.0 | 구형 폰 카메라로 그림책 표지를 알아보고 가족 녹음 또는 AI 음성으로 읽어 주는 가족용 리더(클로바 램프 대체). | [SKILL](skills/personal-storybook-reader/SKILL.md) · [이슈](skills/personal-storybook-reader/ISSUES.md) 🔵9 · [노하우](skills/personal-storybook-reader/KNOWHOW.md) |
| `personal-thek-word-quiz` | ✅ 운영 | v0.1.0 | The-K 매거진 월말고사(wordQuiz.php) 이벤트를 브라우저로 열고 퀴즈를 풀어 응모 폼까지 진행합니다. | [SKILL](skills/personal-thek-word-quiz/SKILL.md) · [이슈](skills/personal-thek-word-quiz/ISSUES.md) |
| `personal-vba-book` | 📦 보관 | - | 과거 Excel VBA 도서 크롤러 원본과 Python 마크다운 서재 마이그레이션 아카이브를 보관한다 (실운영은 picture-book-library). | [SKILL](skills/personal-vba-book/SKILL.md) · [이슈](skills/personal-vba-book/ISSUES.md) |
| `personal-video-note` | ✅ 운영 | v0.2.8 | YouTube 자막을 우선 활용해 슬라이드·시간표시 전사·Obsidian 노트와 구체적인 강의별 요약을 로컬 생성한다. 원하면 NotebookLM 보강용 전달 자료와 검증 절차를 준비한다. | [SKILL](skills/personal-video-note/SKILL.md) · [이슈](skills/personal-video-note/ISSUES.md) 🔵1 · [노하우](skills/personal-video-note/KNOWHOW.md) · [README](skills/personal-video-note/README.md) |
| `personal-video-url` | ✅ 운영 | - | `krcls.kr` 강의 미디어 URL 수집과 YouTube Data API v3 또는 yt-dlp 기반 특정 유튜브 채널 영상 목록 추출(CSV/Markdown/JSON)을 지원한다. 영상은 다운로드하지 않는다. | [SKILL](skills/personal-video-url/SKILL.md) · [이슈](skills/personal-video-url/ISSUES.md) |
| `personal-youtube-desk` | 🔧 개발 | v0.1.0 | 유튜브에서 ○○ 봤는데 △△ 하자고 하면 좋아요·재생목록에서 영상을 찾고, 자동 자막과 화면 자막으로 대본을 만들고, 화면을 찍어 다음 일로 잇는다. 다른 영상 스킬의 입구. | [SKILL](skills/personal-youtube-desk/SKILL.md) · [이슈](skills/personal-youtube-desk/ISSUES.md) 🔵5 |
| `personal-youtube-gemini-kakao-automation` | ✅ 운영 | - | 체슬리 모닝 브리프 YouTube 영상의 Gemini 요약 파이프라인을 실행하고 중단 기간의 요약 백로그를 처리한다. | [SKILL](skills/personal-youtube-gemini-kakao-automation/SKILL.md) · [이슈](skills/personal-youtube-gemini-kakao-automation/ISSUES.md) |
| `personal-youtube-transcript-kakao-bot` | 📦 보관 | - | 유튜브 재생목록의 새 영상 자막을 매일 자동으로 가져와 저장하고, 카카오톡 '나에게 보내기'(또는 디스코드 웹훅)로 알려주는 깃허브 액션 자동화를 만들고, 설정하고, 고쳐 쓰는 스킬. | [SKILL](skills/personal-youtube-transcript-kakao-bot/SKILL.md) · [이슈](skills/personal-youtube-transcript-kakao-bot/ISSUES.md) |

## 공통 유틸

| 스킬 | 상태 | 버전 | 할 수 있는 일 | 문서 |
|---|---|---|---|---|
| `ego-browser` | 🔧 개발 | - | Ego Lite의 `ego-browser` CLI로 브라우저를 조작하고, 사용자 탭과 관리형 TaskSpace 창의 차이를 확인하며 작업 기록·스크린샷을 과업별 폴더에 정리한다. | [SKILL](skills/ego-browser/SKILL.md) · [이슈](skills/ego-browser/ISSUES.md) · [README](skills/ego-browser/README.md) |
| `util-ai-delegate` | 🔧 개발 | v0.1.0 | Codex와 Antigravity CLI 계정을 관리하고 사용량 제한이 생기면 다음 계정으로 작업을 이어 맡긴다. | [SKILL](skills/util-ai-delegate/SKILL.md) · [이슈](skills/util-ai-delegate/ISSUES.md) 🔵35 |
| `util-bat-launcher` | 🔧 개발 | v0.3.0 | 저장소의 모든 bat·cmd 를 분야·스킬별로 모아 보여 주고 더블클릭으로 실행하는 실행기. 찾기, 즐겨찾기, 최근 실행, 실행 중인 것 보기·끄기, 아침 묶음 한꺼번에 켜기, 바탕화면 바로가기. | [SKILL](skills/util-bat-launcher/SKILL.md) · [이슈](skills/util-bat-launcher/ISSUES.md) 🔵3 |
| `util-chrome-profiles` | 🔧 개발 | v0.1.0 | Chrome·Edge 프로필을 그룹으로 묶어 클릭으로 열고, 열린 창을 미리보기로 보며 일괄 입력·변화 없음 감시·타이머 알림을 주는 Windows 앱. 로그인 상태는 그대로 유지된다. | [SKILL](skills/util-chrome-profiles/SKILL.md) · [이슈](skills/util-chrome-profiles/ISSUES.md) · [노하우](skills/util-chrome-profiles/KNOWHOW.md) · [README](skills/util-chrome-profiles/README.md) |
| `util-discord-memo` | ✅ 운영 | - | Discord 메모 채널의 내용을 요약해 공지/리포트로 정리하는 대화형 워크플로를 설명한다. | [SKILL](skills/util-discord-memo/SKILL.md) · [이슈](skills/util-discord-memo/ISSUES.md) |
| `util-edusearch-main` | ✅ 운영 | - | 인디스쿨·수업나누리 등에서 수집한 교육 자료를 내 PC의 로컬 검색 DB로 모아 한 번에 검색하는 개인용 스크래퍼+검색 시스템. | [SKILL](skills/util-edusearch-main/SKILL.md) · [이슈](skills/util-edusearch-main/ISSUES.md) · [README](skills/util-edusearch-main/README.md) |
| `util-map-time` | ✅ 운영 | - | Kakao 지도 기반 로컬 웹 앱. Excel 장소의 이동 거리·시간, 다대다 경로, 중간지점 및 경유지 비교를 제공한다. | [SKILL](skills/util-map-time/SKILL.md) · [이슈](skills/util-map-time/ISSUES.md) · [README](skills/util-map-time/README.md) |
| `util-notebooklm` | 🔧 개발 | v0.1.0 | 긴 PDF 를 Claude 가 통째로 읽지 않도록, Gemini CLI·NotebookLM 이 관련 쪽을 찾고 그 쪽만 잘라 프런티어 모델에 넘기는 찾기·잘라내기·소스 만들기 도구. | [SKILL](skills/util-notebooklm/SKILL.md) · [이슈](skills/util-notebooklm/ISSUES.md) 🔵2 · [노하우](skills/util-notebooklm/KNOWHOW.md) |
| `util-onepage` | 🔧 개발 | v0.1.0 | 정해진 형식의 짧은 글을 흐름 그림·숫자·막대·표·고르기 단추가 있는 한 장(HTML)으로 바꾼다. AI 도 인터넷도 부르지 않아 토큰이 들지 않는다. | [SKILL](skills/util-onepage/SKILL.md) · [이슈](skills/util-onepage/ISSUES.md) 🔵1 |
| `util-pc-checkup` | 🔧 개발 | v0.1.0 | 저장소 크기·안 올린 커밋, git 임시 조각, 시작 프로그램, 드라이브 남은 공간을 표로 보고한다. | [SKILL](skills/util-pc-checkup/SKILL.md) · [이슈](skills/util-pc-checkup/ISSUES.md) |
| `util-pdf-translator` | ✅ 운영 | 스크립트 패키지 v1.0.0 | 영문 PDF를 챕터별로 나누고 Gemini Gems로 번역한 뒤 Discord로 보낸다. | [SKILL](skills/util-pdf-translator/SKILL.md) · [이슈](skills/util-pdf-translator/ISSUES.md) |
| `util-school-print` | ✅ 운영 | - | Windows 한글(HWP) 자동화로 학년/반별 안내장을 배치 인쇄하고 반별 간지를 넣는다. | [SKILL](skills/util-school-print/SKILL.md) · [이슈](skills/util-school-print/ISSUES.md) |
| `util-storagemap` | ✅ 운영 | 패키지 v2.1.0; README는 V3 표기 | 물건 위치와 공간별 2D 배치를 관리하는 Supabase 기반 웹앱이다. README의 V3와 `package.json` 버전 표기가 서로 다르다. | [SKILL](skills/util-storagemap/SKILL.md) · [이슈](skills/util-storagemap/ISSUES.md) · [README](skills/util-storagemap/README.md) |
| `util-transcribe` | 🔧 개발 | v0.1.0 | 녹음 파일을 클로바 노트로 받아써 UTF-8 글 파일로 저장한다. | [SKILL](skills/util-transcribe/SKILL.md) · [이슈](skills/util-transcribe/ISSUES.md) 🔵2 |
| `util-web-scraper` | 🔧 개발 | - | URL의 페이지를 수집해 EduSearch 로컬 검색 인덱스를 갱신한다. | [SKILL](skills/util-web-scraper/SKILL.md) · [이슈](skills/util-web-scraper/ISSUES.md) |
| `util-webtoguide` | ✅ 운영 | - | 웹페이지, 특히 네이버 블로그의 글·이미지를 추출해 출처 링크가 포함된 Markdown 가이드로 변환한다. | [SKILL](skills/util-webtoguide/SKILL.md) · [이슈](skills/util-webtoguide/ISSUES.md) |
| `util-worker-foreman` | 🔧 개발 | v0.3.0 | 작업자들의 긴 답을 그룹별 브리핑으로 뽑아 로컬 Codex·Antigravity 가 해석·답·PC 명령 실행·실기기 대리 확인까지 하고 크롬 프로필 매니저로 보낸다. 선생님 판단만 선생님 몫. | [SKILL](skills/util-worker-foreman/SKILL.md) · [이슈](skills/util-worker-foreman/ISSUES.md) 🔵37 · [노하우](skills/util-worker-foreman/KNOWHOW.md) |
| `workflow-hub-main` | ✅ 운영 | - | Antigravity(기획)→Cursor(구현)→Codex(점검) 삼각 협업과 GitHub 중심 AI 워크플로우 규칙·프로젝트 템플릿 모음. | [SKILL](skills/workflow-hub-main/SKILL.md) · [이슈](skills/workflow-hub-main/ISSUES.md) · [README](skills/workflow-hub-main/README.md) |

## 범례

| 상태 | 의미 |
|---|---|
| ✅ 운영 | 실제로 사용 중 |
| 🔧 개발 | 만드는 중이거나 미완성 |
| 📦 보관 | 더 이상 쓰지 않지만 참고용으로 둠 |
| ❔ 확인 필요 | 상태를 아직 정하지 않음 |

🔵 숫자 = `ISSUES.md`의 '진행 중' 항목 수
