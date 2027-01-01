# claude-web-188 일지

- 2026-12-26 13:51 T145 시작 (브랜치 task/T145-parent-ui)
- 2026-12-26 13:53 T145 진행 — core 에 '책이 아님' 빼기 규칙(Shelf·NotBooks)과 시험 4개(BookCatalogTest 8개 통과) / 다음: 어른 화면·표지 찍기 화면
- 2026-12-26 13:55 T145 진행 — 어른 화면(작은 표지·책 아님/되돌리기·진행 막대)과 저장 뒤 '다음 책' 화면. 자원 링크·화면 코드 형 검사(안드로이드 부품은 가짜) 통과, 실제 앱 빌드·lint 못 함 / 다음: 점검 후 PR
- 2026-12-26 13:56 T145 PR 올림 — 어른 화면 다듬기. BookCatalogTest 8개 통과, 앱 빌드·lint 는 못 함(교사 PC 에서)
- 2026-12-27 05:46 T268 시작 (브랜치 task/T268-sheet-screen)
- 2026-12-27 05:48 T268 진행 — 찍기·확인·담기·이름 붙이기 화면과 어른 화면 단추·'N장' 줄을 씀(빌드 안 돌려 봄) / 다음: PR 올려 자동 검사(storybook-android) 확인
- 2026-12-27 05:55 T268 PR 올림 — #309 (합치기: 총괄). 자동 검사 storybook-android(core 시험·앱 빌드·lint) 통과, 화면은 눌러 보지 못함(T266·T267 합친 뒤 총괄이 가상 폰·노트9 시험)
- 2026-12-28 08:17 S8 (personal-daily-intake) 시작 (브랜치 task/S8-personal-daily-intake-feelings-blocklist)
- 2026-12-28 08:17 S8 (personal-daily-intake) PR 올림 — PR #313 사후 검토: 덧붙일 때 앞머리 속성 깨짐(ISSUE-013) 고침, .env.example 의 일기 DB 칸 삭제. 시험 31개 통과, 카탈로그 점검 통과
- 2026-12-28 11:01 docs/storybook-pc-naming-note PR 올림 — #322 검토에서 본 주의점을 ISSUE-017 로 적음(문서만), build_catalog --check 확인
- 2026-12-29 14:16 T288 시작 (브랜치 task/T288-work)
- 2026-12-29 14:24 T288 PR 올림 — send_one.py(fill·send·cancel)와 가짜 화면 시험. tests 790 통과(1 건너뜀, selenium 설치 환경), 로컬 크롬+가짜 하이톡 화면 확인, 카탈로그 점검 통과. 실제 하이톡은 안 씀(확인할 것은 PR 설명)
- 2026-12-29 14:37 T288 PR 올림 — #339 검토(claude-web-176) 고침: 「이름 학부모(별명)」 방, DIV 글 칸(execCommand 로 넣기·보냄 셀 때 칸 빼기), 꺼진 보내기는 blocked. 실제 모양 가짜 화면(크롬)·tests 통과, 카탈로그 점검 통과
- 2026-12-29 14:45 T288 PR 올림 — #339 재검토(claude-web-176) 고침: 별명은 짝이 맞는 괄호 하나만 뗌(두 분이 든 방 제목은 unsure). tests 805 통과·1 건너뜀, 카탈로그 점검 통과
- 2027-01-01 20:31 T305 시작 (브랜치 task/T305-video-cards)
- 2027-01-01 20:35 T305 진행 — cards.py(run·check·verify·sheet·status)와 파일 추가 단추 기다리기, 가짜 시험 통과 / 다음: ISSUES·SKILL.md 기록, PR
- 2027-01-01 20:36 T305 PR 올림 — cards.py·파일 추가 단추 기다리기. 새·관련 시험 통과, 유튜브 창구 시험 3개는 변경 전에도 실패(리눅스), build_catalog --check 통과. 진짜 영상은 안 돌림(T306)
