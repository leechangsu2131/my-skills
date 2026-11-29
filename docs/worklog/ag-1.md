# ag-1 일지

- 2026-11-26 13:46 T89 시작 (브랜치 task/T89-classroom-tools-bundle)
- 2026-11-26 13:51 T89 PR �ø� ? web/tools.js ���� �Լ�(Ÿ�̸ӡ���ǥ�� �̱⡤����), index.html ���� ���� ĭ, assistant_server.py /tools.js ���, tests/test_tools.js 33�� ���. Ȯ��: node tests/test_tools.js ��� ���, pytest test_assistant_server.py 33�� ���
- 2026-11-26 13:52 T53 시작 (브랜치 task/T53-manual-checklist)
- 2026-11-26 13:54 T53 PR �ø� ? docs/checklist-manual.md �ۼ� (12�� ����, �׸� '������ ������ �� ��' üũ����Ʈ). Ȯ��: ����� ���� ���� ���� üũ
- 2026-11-26 13:55 T72 시작 (브랜치 task/T72-compress-stages)
- 2026-11-26 14:15 그만둠 — T89·T53 완료 후 T72(뒤 단계 한 번에 줄이는 단추) 브랜치에서 index.html paceInfo/flag 부분 파악까지 진행. 다음에는 web/tools.js 에 남은 단계 분 비례 감소 순수 함수(꼭 해야 함 keep 단계 덜 줄임)와 tests/test_tools.js 시험을 추가하고 web/index.html 에 단추 연결하면 됨
- 2026-11-28 21:34 chrome-profiles 시작 (브랜치 task/chrome-profiles-pause-close-url) — 일시 중지 일괄 닫기, 트리 우클릭 닫기, 사이트 이동 기본값
- 2026-11-28 21:40 chrome-profiles 합칠 준비 — 일시 중지 일괄 닫기 버튼(pause_close_button), 트리 다중/단일 우클릭 창 닫기 메뉴, 사이트 이동 기본값(https://claude.ai/projects) 구현 및 SKILL.md·ISSUES.md 반영. 확인: py_compile 통과, pytest 32개 통과(사본 config/pauses + close_window·QMenu 대역)
- 2026-11-29 06:20 그만둠 — 교사(오케스트레이터) 지시로 main에 task/chrome-profiles-pause-close-url 합침(T110·T112는 이미 main에 반영 완료 확인), py_compile·build_catalog --check·pytest 32개 통과 후 푸시 완료. 다음에는 새 일 진행 가능
- 2026-11-29 08:44 시작 (브랜치 task/chrome-profiles-backlog-ideas) — 교사 아이디어 2건(ISSUE-014 계정별 프로젝트 ID 기억, ISSUE-015 답변 살짝 띄워 주기) ISSUES.md 백로그 기록 및 일시 정지 일괄 닫기 증상 확인 중
- 2026-11-29 08:47 합칠 준비 — 왼쪽 위 '일괄 닫기 ▾' 드롭다운 메뉴(고른 프로필·전체 닫기 / ⏸ 일시 중지된 창만 닫기 / ⏱ 시간 다 된 창 닫기) 추가 및 SKILL.md·test_chrome_profiles_ui.py 반영. 확인: py_compile, build_catalog --check, pytest 33개 통과
- 2026-11-29 09:24 진행 — ISSUES.md 백로그에 ISSUE-016(답변 완료 후에도 '진행 중' 표시 문제), ISSUE-017(열린 탭 많을 때 클로드 기준 보기) 추가
- 2026-11-29 09:34 진행 — ISSUES.md 백로그에 ISSUE-018(90% 사용 경고와 완전 일시 중지 구분) 추가
- 2026-11-29 09:36 그만둠 — main에 task/chrome-profiles-backlog-ideas(일괄 닫기 ▾ 드롭다운, ISSUE-014~018 백로그) 합침. py_compile·build_catalog --check·pytest 33개 통과 후 푸시·브랜치 정리 완료
- 2026-11-29 12:53 합칠 준비 — util-chrome-profiles 를 교사 PC 로컬 작업자(--grade P) 전용으로 제한(tools/claim_task.py LOCAL_ONLY_SKILLS, SKILL.md·ISSUES.md, tests/test_claim_task.py 시험 추가)
- 2026-11-29 13:00 진행 — ISSUES.md 백로그에 ISSUE-019(chrome://settings/onStartup 시작 페이지 일괄 설정 + 배경·테마 연결) 추가
- 2026-11-29 13:46 그만둠 — main에 task/claim-task-local-chrome-profiles(util-chrome-profiles 로컬 전용 제한·ISSUE-019) 합침. build_catalog --check, py_compile, pytest 34개 + UI 테스트 4개 통과 확인 후 푸시·브랜치 정리 완료. 다음에는 ISSUE-016/018/019/014 중 교사 선택 항목 진행 가능
- 2026-11-29 13:58 합칠 준비 (브랜치 task/chrome-profiles-claude-priority-codex-ag) — 클로드 창·탭 우선 읽기(ISSUE-017 1차) + 트리 코덱스·안티그래비티 열 추가(시작 URL 폭 축소, Alt+클릭·더블클릭·우클릭 토글, 1달/1주 갱신일 `⏸ MM/DD` 표시·자동 해제, ISSUE-020). 확인: build_catalog --check 문제 없음, py_compile 통과, 비-GUI pytest 29개 + UI pytest 6개 통과
