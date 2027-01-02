# claude-web-195 일지

- 2026-12-25 10:37 S8 (teacherlesson-guide) 시작 (브랜치 task/S8-teacherlesson-guide-5)
- 2026-12-25 10:38 진행 — page_ranges.json 값을 진도표 행 JSON 에 채우는 mapper/apply_page_ranges.py + 시험·checks 추가(mapper 시험 64개, guide_page_ranges 3/3). 다음: SKILL.md·mapper README·ISSUE-001 갱신 뒤 PR
- 2026-12-25 10:39 PR 올림 — S8 (teacherlesson-guide): 지도서 쪽 범위를 진도표 행 JSON 에 채우는 mapper/apply_page_ranges.py + 문서. 확인: mapper 시험 64개 통과, checks/guide_page_ranges 3/3, build_catalog --check 통과. 실제 지도서·시트로는 확인 안 함
- 2026-12-25 12:27 진행 — PR #296 검토(claude-web-179) 고칠 것 2건 반영: 있는 파일 덮어쓰기 막음 + SKILL.md 올리기 경고(총괄 수정안, 문구 2곳 바로잡음). mapper 시험 65개·guide_page_ranges 3/3 통과. 다음: 179 재검토·합치기
- 2026-12-25 12:55 S8 (classmanage-semester-grading) 시작 (브랜치 task/S8-classmanage-semester-grading-3)
- 2026-12-25 12:56 진행 — ISSUE-005 빈틈(명단에 없는 이름과 함께 적힌 기록을 '혼자'로 셈) 고침 + SKILL.md FEW_RECORDS 설명 맞춤, 시험 36개 통과(새 1개, 고치기 전 실패 확인). 다음: PR
- 2026-12-25 12:56 PR 올림 — S8 (classmanage-semester-grading): ISSUE-005 명단 밖 이름 처리 + FEW_RECORDS 설명. 시험 36개·build_catalog --check 통과, 실제 Supabase 로는 안 돌림(확인 필요)
- 2026-12-26 13:51 T146 시작 (브랜치 task/T146-reading-places)
- 2026-12-26 13:52 진행 — T146 ReadingPlaces.kt·시험 10개 작성, 대용 방식(Gradle 내장 코틀린)으로 통과. 다음: PR
- 2026-12-26 13:53 PR 올림 — T146 ReadingPlaces(읽던 곳 계산 규칙). 시험 10개 통과(Gradle 내장 코틀린+JUnit4 대용, ./gradlew 는 내려받기가 막혀 못 돌림 → 자동 검사에서 확인)
- 2026-12-27 05:46 T267 시작 (브랜치 task/T267-pending-covers)
- 2026-12-27 05:54 진행 — T267 PendingCovers.kt·시험 9개(core 49개 통과, kotlinc 2.0.21+우분투 OpenCV 4.6 대용) / 다음: phone.py covers·name 과 시험
- 2026-12-27 05:55 진행 — T267 phone.py covers·name, 시험(파이썬 24개 통과, adb 가짜) / 다음: PR
- 2026-12-27 05:55 PR 올림 — T267 #310 (core 49개·파이썬 24개 통과, 실제 폰 확인은 총괄)
- 2026-12-28 11:57 T278 시작·진행 (브랜치 task/T278-gear-one-second-hold) — 읽는 중 ⚙ 1초 누르기, ToddlerRulesTest 7개 통과(kotlinc 2.0.21, kotlin.test 는 JUnit 대용), build_catalog --check 확인. 폰·가상 폰 확인 전 / 다음: PR 자동 검사·검토
- 2027-01-02 PR #371(T309) 검토·합치기 — 뺀 슬라이드가 --all 에서 되살아나던 것 고침(4db6ef57), test_scenes 59개 통과. TASKS 완료·의도 쪽지 6절·ISSUE-005 기록
- 2027-01-02 18:47 T316 이어받음 (브랜치 task/T316-where-unfinished, 총괄이 넘김 — 188 은 23:00 까지 소진. claim_task 는 'PR 올림' 이라 막아 손으로 적음) / 다음: 열린 PR 줄에 소진·풀림 시각, 검토 중 표시, PR #343 닫기
- 2027-01-02 18:53 T316 진행 — 열린 PR 줄에 소진·풀림 시각, 검토 중 → 기다리기, 시험 7개 추가(6개는 고치기 전 실패) / 다음: 실제 출력, PR 설명, #343 닫기
