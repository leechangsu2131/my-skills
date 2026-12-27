# claude-web-178 일지

- 2026-12-17 19:24 S8 (teacherlesson-guide) 시작 (브랜치 task/S8-teacherlesson-guide-2)
- 2026-12-17 19:45 S8 (teacherlesson-guide) PR 올림 — auto_split 대체 규칙에 국어 모양(3~4차시 / 14차시, 이 차시는 ‘…’ 학습) 추가(ISSUE-001 이어서). tests/test_auto_split.py 98개 통과(새 5개는 고치기 전 실패 확인). 실제 국어 지도서로는 교사 PC 확인 필요(TEACHER_TODO). 다음: 없음
- 2026-12-17 19:21 T128 시작 (브랜치 task/T128-work)
- 2026-12-17 19:25 T128 진행 — foreman.py skills <그룹>(저장소 skills/*/SKILL.md 목록)·새 대화 칸 '스킬:' 줄(send 가 글 앞에 SKILL.md 먼저 읽기 한 줄)·finish 끝 안내 구현, 시험 12개 추가(통과). 다음: PR 올리기
- 2026-12-17 19:27 T128 PR 올림 — 저장소 길(skills 목록·'스킬:' 줄·finish 안내). util-worker-foreman 시험 110개 통과(새 12개), main 에서도 실패하는 2개는 그대로. 진짜 매니저로 send 확인은 교사 PC
- 2026-12-18 20:30 S8 (util-worker-foreman) 이어받음 (브랜치 task/S8-util-worker-foreman-2, 앞 — claude-web-소연: 2026-12-18 07:43 S8 (util-worker-foreman) 그만둠 — 시험 114개 통과, 열린 이슈(053·057·058 등))
- 2026-12-18 20:50 S8 (util-worker-foreman) PR 올림 — ISSUE-045·046·047 에 '→ 노하우' 줄 3개 추가(요령은 KNOWHOW.md 에 이미 있어 가리키기만). 카탈로그 경고 3개 해소, 시험 117 통과. 남은 경고 ISSUE-097·098 은 util-chrome-profiles(범위 밖)
- 2026-12-25 12:36 S8 (classmanage-semester-grading) 시작 (브랜치 task/S8-classmanage-semester-grading-2)
- 2026-12-25 13:05 S8 (classmanage-semester-grading) PR 올림 — ISSUE-005 남은 건수 고침: 수집_요약·화면의 '기록이 적은 학생'이 여러 학생 함께 기록을 근거로 세지 않음(collect.few_records). 시험 35 통과(새 1개, 고치기 전 실패 확인), build_catalog --check 통과. 실제 Supabase 로는 안 돌림(확인 필요). 다음: 없음(남은 열린 이슈는 실제 나이스 확인·선생님 결정 필요)
- 2026-12-25 12:52 S8 (teacherlesson-guide) 시작 (브랜치 task/S8-teacherlesson-guide-6)
- 2026-12-25 13:00 S8 (teacherlesson-guide) 진행 — mapper/update_sheet_page_ranges.py(시트 행의 쪽 범위 칸만 바꿈, 기본 미리보기)·덮인 머리글 처리·가짜 시험 9개(74 통과)·SKILL 3-B·ISSUE-001·TEACHER_TODO. 다음: 점검 뒤 PR
- 2026-12-25 13:05 S8 (teacherlesson-guide) PR 올림 — 시트에 있는 행의 쪽 범위 칸만 바꾸는 mapper/update_sheet_page_ranges.py(ISSUE-001). mapper 시험 74 통과(새 9), checks/guide_page_ranges.py 3/3, build_catalog --check·check_privacy 통과. 실제 시트·지도서로는 안 돌림(TEACHER_TODO 👀). 다음: 없음(남은 열린 항목은 교사 PC 확인·선생님 결정)
- 2026-12-25 13:05 S8 (teacherlesson-guide) 진행 — PR #298 검토(claude-web-179) 반영: SKILL 3-B 의 sync_semester2 --apply 안내를 빼고 Supabase 반영 길이 없다고 고침(ISSUE-001 '남음'에도). 다음: 179 재검토·합치기
- 2026-12-26 13:52 T143 시작 (브랜치 task/T143-android-ci)
- 2026-12-26 13:52 T143 진행 — storybook-android.yml 작성(이 PC 는 Gradle·SDK 내려받기가 막혀 로컬 실행 못 함) / 다음: PR 에서 초록 확인 뒤 임시 paths 줄 빼기
- 2026-12-26 13:59 T143 PR 올림 — #304. 임시 paths 줄을 둔 0d58bf6a 에서 자동 검사 초록(core 시험 16 통과, :app:assembleDebug·:app:lintDebug 성공, NewApi 는 오류 설정이라 0), 그 뒤 임시 줄 뺌. 로컬은 Gradle·SDK 내려받기 막혀 못 돌림. .github/ 라 합치기는 교사 PC
- 2026-12-28 08:08 T276 시작 (브랜치 task/T276-toddler-screen)
- 2026-12-28 08:09 T276 PR 올림 — 아기 화면: 큰 그림 안내·상태 소리·⚙ 3초·연타 무시. 순수 코드 시험 10개 통과(새 3 + ReaderSession 7, kotlinc), build_catalog --check 통과. 앱 빌드·lint 는 PR 자동 검사로, 폰·가상 폰 확인은 T277 때 교사 PC
