# 노하우 정리본 (docs/knowhow)

여러 스킬이 함께 다루는 화면·도구의 **"다음에 바로 쓰는 매뉴얼"**을 모아 두는 곳이다.

| 파일 | 다루는 것 | 읽는 스킬 |
|---|---|---|
| [neis.md](neis.md) | 나이스(NEIS) 접속·화면 열기·읽기·저장·확인창·결재선·화면별 정보·오류 문구별 처방 | admin-neis-bot, classmanage-semester-grading, classmanage-evaluate-to-neis, teacherlesson-from-neis |
| [ui-automation.md](ui-automation.md) | 화면 읽고 단추 누르기(Windows UIA·브라우저): 기록 먼저·흔한 이름 금지·성공 신호 표·증상 표 | util-chrome-profiles, util-worker-foreman(recruit), 로그인 자동 클릭·웹 AI 창 자동화 |
| [teacher-taste.md](teacher-taste.md) | **선생님 취향**: 화면·도구를 만들거나 고칠 때 견줄 기준(손 덜 가게·한눈에·방해 없이·키보드·안 될 때), §7 은 학생 화면. 만들기 전에 쓰는 표는 [INTENT.md](../templates/INTENT.md) | 화면이 있는 모든 스킬(teacherlesson-assistant, util-chrome-profiles …) |
| [quiet-window.md](quiet-window.md) | **창을 앞으로 안 꺼내고** 읽기·열기·글 넣기·누르기: 상황별 방법·되돌리는 법·확인된 화면·증상 표 | 창을 다루는 모든 스킬(util-chrome-profiles, util-worker-foreman, util-ai-delegate, util-bat-launcher, admin-neis-bot, admin-edufine, admin-gbetalk, personal-daily-intake 등) |
| [specialists.md](specialists.md) | 분야별 담당 창(3D 프린터 = 185, 보고서 = Edge 네이버, 공문·한글 문서 = Edge 한멜): 이 일은 누구에게, 어느 대화로 | 총괄(모든 스킬) |
| [ai-sources.md](ai-sources.md) | 웹 AI별 맡길 일·명령·한도·주의점(2026-12-27) | 총괄(모든 스킬) |
| [delegation.md](delegation.md) | 고치는 일 맡기기(총괄 → Codex·Antigravity): 증거 먼저·지시서에 넣을 것·돌리기·검토 체크 | 총괄(모든 스킬), util-ai-delegate |
| [duet.md](duet.md) | 클로드 듀엣에 맡기기(한시 2027-01-09 까지): 크레딧 규칙·시킬 때 붙이는 글·결과 읽어 오기 | 총괄(모든 스킬) |
| [transcription.md](transcription.md) | 수업 녹음·강의 영상 전사: 자막 선택·모델 확인·GPU·VAD·교차 검토 | util-transcribe, teacherlesson-assistant, personal-youtube-desk, personal-video-note, personal-youtube-transcript-kakao-bot, personal-mp3-baby |
| [shared-state-files.md](shared-state-files.md) | 여러 실행이 함께 쓰는 파일(윈도우): 가끔 나는 `PermissionError`·빈 값으로 덮임·가끔 실패하는 시험 가리는 법 | 상태·설정 JSON 을 여러 실행이 함께 쓰는 스킬(util-ai-delegate, util-chrome-profiles 등) |
| [env-file.md](env-file.md) | 중앙 `.env` 가 옛 모양으로 돌아갔을 때: 확인·되살리기·되풀이 막기 | `.env` 를 고치는 모든 AI |
| [school-reports.md](school-reports.md) | 학교 결과보고서: 근거 찾는 곳·쓰는 법·한글 쪽수 확인·겹치는 문서 | util-ai-delegate, admin-teacher-evaluation, admin-yearend-forms, teacherlesson-aiep-courseware |

## 이슈 로그와 무엇이 다른가

> 한 스킬만 쓰는 요령은 여기가 아니라 그 스킬의 `SKILL.md` '## 고칠 때'(길면 `KNOWHOW.md`)에 둔다(본보기 `skills/util-chrome-profiles/KNOWHOW.md`). 이 폴더는 **여러 스킬이 함께 쓰는** 화면·도구만.

| | `skills/<스킬>/ISSUES.md` | `docs/knowhow/<분야>.md` |
|---|---|---|
| 성격 | 일기: 그날 무엇이 왜 안 됐고 어떻게 했나 | 매뉴얼: 다음에 무엇을 어떻게 하나 |
| 순서 | 날짜·상태(진행 중/백로그/해결) | 할 일 순서(접속 → 열기 → 읽기 → 저장 → …) + 오류 문구 표 |
| 쓰는 법 | 덧붙인다 | 고쳐 쓴다(같은 내용은 한 줄로 합치고, 틀린 것은 지운다) |
| 언제 읽나 | 그 문제를 더 자세히 알아야 할 때 | 일을 시작할 때, 막혔을 때 |

## 새 스킬을 만들 때

1. 위 표에서 다룰 화면·도구의 정리본이 있는지 본다.
2. 있으면 **만들기 전에** 그 파일의 §0(시작 전 체크), **참고 구현**, 화면 카드를 읽는다.
3. 코드는 그 스킬 안에 스스로 만든다. **공용 코드(여러 스킬이 함께 부르는 도우미)는 만들지 않는다** — 한 곳을 고치면 쓰는 스킬이 모두 깨질 수 있다(교사 결정 2026-12-08). 참고 구현에서 필요한 만큼 가져와 고쳐 쓴다.
4. 새 `SKILL.md` 맨 위에 정리본 안내 한 줄(양식 `docs/templates/SKILL.md` 에 있음). 빠뜨리면 `python tools/build_catalog.py --check` 가 경고한다(코드에 `gbe.neis.go.kr`·`doOpenMenuToMdi`·`openMdiMenu` 가 있는 스킬).
5. 만들면서 새로 알게 된 것은 이슈(경위) + 정리본(규칙)에 같은 커밋으로.

## 새 분야 파일을 만들 때

같은 화면·도구의 노하우가 **두 스킬 이상**에 흩어지기 시작하면 만든다(예: 에듀파인, 사용자 Chrome CDP). 한 스킬만 쓰는 노하우는 그 스킬 `SKILL.md`(또는 `references/`)에 둔다.
모양은 `neis.md` 를 따른다: §0 시작 전 체크 → 할 일 순서의 절 → 화면 카드 → 증상→처방 표 → 참고 구현 → 이 파일을 고치는 법. 위 표에 한 줄 더하고, 그 분야를 알아볼 코드 표시를 `tools/build_catalog.py` 의 `KNOWHOW` 에 한 줄 더한다.
