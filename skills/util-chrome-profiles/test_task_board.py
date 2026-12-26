"""task_board 시험(저장소 없이 글만으로)."""
import task_board as tb

MD = """
| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 상태 |
|---|---|---|---|---|
| T53 | 수행평가 시험지·목록 페이지 올리기(요청): 도덕 `mor-3-2-6-perf` | `tests/student_mor-3-2-6-perf.html` | 기준 | 선생님 |
| T54 | 수행평가 시험지 올리기: 국어 `kor-3-2-media-perf` | `tests/x.html` | 기준 | 막힘(배포는 12-02 끝남, 목록은 T53 뒤) |
| T58 | 도덕 수행평가 서술형: `mor-3-2-6-perf` `mor-3-2-7-perf` | `tests/performance.html` | 기준 | 선생님 |
| T59 | 수행평가 시험지 올리기: 수학 `math-3-2-6-perf` | `tests/y.html` | 기준 | 진행(claude-web-163 12-03 05:08) |
| T40 | 옛 일 `mor-3-2-6-perf-old` | `a.html` | 기준 | 완료 |
"""
SUBJECTS = [   # 최근 것부터
    "[claude-web-164] T58 상태 갱신",
    "[claude-web-167] T54 목록 연결은 T53 합친 뒤라 막힘",   # 뒤쪽 T53 은 소유 아님
    "[claude-web-164] T53 시작",
    "[claude-web-168] T55·T56 등록",
]
LOGS = ["docs/worklog/claude-web-167-T54.md", "docs/worklog/claude-web-167.md"]


def board():
    tasks = tb.parse_tasks(MD)
    return {"tasks": tasks, "owners": tb.owners_from(tasks, SUBJECTS, LOGS)}


def test_parse_and_status():
    t = tb.parse_tasks(MD)
    assert set(t) == {"T53", "T54", "T58", "T59", "T40"}
    assert tb.status_head(t["T54"]["status"]) == "막힘"
    assert not tb.is_done(t["T54"]["status"])   # 괄호 안 '끝남' 으로 끝났다고 보지 않음
    assert tb.is_done(t["T40"]["status"])


def test_short_task_name_rules_and_parse_keeps_text():
    assert tb.task_name("**받은노트 정리** — (선생님 요청) 긴 설명") == "받은노트 정리"
    assert tb.task_name("**받은노트 정리** – 긴 설명") == "받은노트 정리"
    assert tb.task_name("**받은노트 정리** - 긴 설명") == "받은노트 정리"
    assert tb.task_name("**자동 검사**: 설명") == ""
    assert tb.task_name("**" + "가" * 21 + "** — 설명") == ""
    raw = "**받은노트 정리** — (요청) 긴 설명"
    task = tb.parse_tasks(f"| 번호 | 할 일 | 상태 |\n|---|---|---|\n| T148 | {raw} | 열림 |") ["T148"]
    assert task["text"] == raw and task["name"] == "받은노트 정리"


def test_owners():
    o = board()["owners"]
    assert o["T53"] == ["claude-web-164"]
    assert o["T54"] == ["claude-web-167"]
    assert o["T59"] == ["claude-web-163"]   # 상태 칸 '진행(…)' — 커밋에 없어도
    assert tb.lead_ids("T55·T56 등록") == ["T55", "T56"]


def test_checklist_flags():
    rows = {r["key"]: r for r in tb.checklist(board(), ["mor-3-2-6-perf", "mor-3-2-7-perf", "math-3-2-5-perf"])}
    assert rows["mor-3-2-6-perf"]["flag"] == "dup"   # T53·T58, 끝난 T40(-old)은 다른 이름
    assert [t["id"] for t in rows["mor-3-2-6-perf"]["tasks"]] == ["T53", "T58"]
    assert rows["mor-3-2-7-perf"]["flag"] == ""
    assert rows["math-3-2-5-perf"]["flag"] == "none"


def test_worker_tasks_and_label():
    b = board()
    assert [t["id"] for t in tb.worker_tasks(b, "", "164")] == ["T58", "T53"]
    assert [t["id"] for t in tb.worker_tasks(b, "claude-web-163", "아무")] == ["T59"]
    assert tb.worker_tasks(b, "", "16") == []   # '-16' 으로 끝나는 작업자 없음
    assert tb.task_label(b["tasks"]["T59"]) == "T59 수행평가 시험지 올리기 math-3-2-6-perf · 진행"
    assert tb.short_owner("claude-web-163") == "163"


def test_current_task_only_when_in_progress():
    b = board()
    assert tb.current_task(b, "claude-web-163", "") == "T59"   # '진행(…)'
    assert tb.current_task(b, "", "167") == ""   # 막힘은 지금 하는 일이 아님
    assert tb.current_task(b, "", "999") == ""


def test_header_columns_obsidian_and_grade():
    """머리줄로 '상태'·'작업자' 칸 찾기(옵시디언: 상태 뒤 작업자 칸), my-skills '등급·상태' 칸의 'P · '."""
    md = "\n".join([
        "| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 상태 | 작업자 |", "|---|---|---|---|---|---|",
        "| T1 | 체크리스트 | a.md | 병합 | 병합 (MR !7) | claude-161 |",
        "| T21 | 일기 되돌림 | daily/ | 확인 | 진행 | claude-web-162 |",
        "| T18 | 일기 옮기기 | daily/ | 확인 | 진행 (1차: 25편) | claude-162 |",
        "", "| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |", "|---|---|---|---|---|",
        "| T105 | 창 고치기 | x.py | 됨 | P · 진행(claude-code 12-03) |",
        "| T120 | 알림장 | y.py | 됨 | P · 열림 |"])
    tasks = tb.parse_tasks(md)
    assert tasks["T1"]["status"] == "병합 (MR !7)" and tb.is_done(tasks["T1"]["status"])
    assert tasks["T21"]["worker"] == "claude-web-162" and not tb.is_done(tasks["T21"]["status"])
    assert tb.status_head(tasks["T120"]["status"]) == "열림"
    owners = tb.owners_from(tasks, [], [])
    assert owners["T21"] == ["claude-web-162"] and owners["T105"] == ["claude-code"] and owners["T18"] == ["claude-162"]
    assert "T120" not in owners


def test_gdoc_board_from_markdown_export():
    """구글 문서 작업표(투자 TASKS_작업판 모양): 빈 머리줄 뒤 '| 번호 |' 줄, U1203-1 같은 번호, 역슬래시 이스케이프."""
    md = "\n".join([
        "## **잡을 수 있는 일**", "",
        "|  |  |  |  |  |  |  |  |", "| :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |",
        "| 번호 | 할 일 | 건드리는 것 | 유형 | 실행 | 끝난 기준 | 상태 | 작업자 |",
        r"| T2 | 구글 문서(.gdoc) 읽기 | SKILL.md | 환경 | PC | 적힌다 | 대기 |   |",
        r"| P3 | margin\_history 고치기 | scripts/fetch\_margin\_history.py | 스크립트 | PC | 끝 | 대기 |   |",
        r"| U1203-2 | 소수점 거래 소급 \[토스\] | 시트 | 매매 반영 | 웹 가능 | 확인 | 진행 | claude-web-170 |",
        r"| T1 | 문구 통일 \\\[완료\\\] | 총괄 | 문서 | 웹 가능 | 확인 | 완료 |   |",
        "", "## 잠긴 일", "|  |  |", "| :-: | :-: |", "| 번호 | 이유 |", "| S3 | 사람이 정리 |", "| P4 | 규칙 먼저 |"])
    b = tb.read_gdoc_board("x" * 30, export=lambda doc_id: md)
    assert b["error"] == "" and set(b["tasks"]) == {"T2", "P3", "U1203-2", "T1"}
    assert b["tasks"]["P3"]["files"] == "scripts/fetch_margin_history.py"
    assert b["owners"] == {"U1203-2": ["claude-web-170"]} and tb.is_done(b["tasks"]["T1"]["status"])
    assert tb.read_gdoc_board("x" * 30, export=lambda d: "글만")["error"].startswith("구글 문서에서")
    assert tb.read_gdoc_board("x" * 30, export=lambda d: 1 / 0)["error"].startswith("구글 문서 읽기 실패")
    url = "https://docs.google.com/document/d/1uSoI1XOZGX37kZr7Dn_sa4eGL0qhGFKW7_8bG7szf7A/edit?usp=drivesdk"
    assert tb.gdoc_id(url) == "1uSoI1XOZGX37kZr7Dn_sa4eGL0qhGFKW7_8bG7szf7A" == tb.gdoc_id("gdoc:" + tb.gdoc_id(url))
    assert tb.gdoc_id("HomePage") == "" and tb.gdoc_id(r"%USERPROFILE%\Documents\obsidian-vault") == ""


def test_gdoc_investment_number_cell_splits_id_and_name():
    md = "\n".join([
        "| 번호 | 할 일 | 상태 | 작업자 |", "|---|---|---|---|",
        "| T11 비중조절 | **비중조절** — 비중 맞추기 | 진행 | claude-web-11 |",
        "| T11-1 비중조절 | **비중조절** — 세부 작업 | 대기 |   |",
        "| U1203-1 | **소수점 거래 소급** — 거래 기록 | 진행 | claude-web-12 |",
        "| P5 | **시트 확인** — 계산 확인 | 대기 |   |",
    ])
    tasks = tb.parse_tasks(md)
    assert set(tasks) == {"T11", "T11-1", "U1203-1", "P5"}
    assert tasks["T11"]["name"] == tasks["T11-1"]["name"] == "비중조절"
    assert tasks["U1203-1"]["name"] == "소수점 거래 소급" and tasks["P5"]["name"] == "시트 확인"


def test_parse_merge_subject():
    got = tb.parse_merge_subject(
        "merge: task/S8-… (PR #277, 작성 claude-web-소연, codex, 검토 claude-web-176, 합침 claude-web-176)"
    )
    assert got == {
        "branch": "task/S8-…",
        "kind": "PR",
        "number": 277,
        "ref": "PR #277",
        "authors": ["claude-web-소연", "codex"],
        "reviewer": "claude-web-176",
        "merger": "claude-web-176",
    }
    mr = tb.parse_merge_subject("merge: task/T12 (MR !45, 작성 claude-web-163, 검토 , 합침 claude-web-175)")
    assert mr["kind"] == "MR" and mr["number"] == 45 and mr["reviewer"] == "" and mr["merger"] == "claude-web-175"
    assert tb.parse_merge_subject("Merge pull request #289 from leechangsu2131/task/T128-work") is None
    assert tb.parse_merge_subject("fix: something") is None
    assert tb.parse_merge_subject("merge: task/cp-121 — 코드 블록") is None


def test_lock_refs():
    assert tb.lock_refs("🔒T129 🔒T12 먼저") == ["T129", "T12"]
    assert tb.lock_refs("🔒T129 중복 🔒T129") == ["T129"]
    assert tb.lock_refs("선행 없음") == []


def test_task_history():
    from datetime import datetime
    now = datetime(2026, 12, 18, 12, 0)
    md = "\n".join([
        "| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 상태 |",
        "|---|---|---|---|---|",
        "| T130 | 나중 일 🔒T53 🔒T40 | a.py | 됨 | 열림 |",
        "| T9 | 작은 번호 일 | b.py | 됨 | 진행(claude-web-164) |",
        "| T53 | 선행 일 | c.py | 됨 | 진행 |",
        "| T40 | 4일 전 끝남 | d.py | 됨 | 완료 |",
        "| T30 | 6일 전 끝남 | e.py | 됨 | 완료 |",
        "| T10 | 날짜 없는 옛 완료 | f.py | 됨 | 완료 |",
    ])
    tasks = tb.parse_tasks(md)
    merges = [
        {"at": "2026-12-14T10:00:00+09:00",
         "subject": "merge: task/T40-done (PR #277, 작성 claude-web-소연, codex, 검토 claude-web-176, 합침 claude-web-176)"},
        {"at": "2026-12-12T10:00:00+09:00",
         "subject": "merge: task/T30-old (PR #260, 작성 claude-web-170, 검토 claude-web-175, 합침 claude-web-175)"},
    ]
    worklog = {
        "claude-web-163": [
            "- 2026-12-17 09:00 T53 시작 (브랜치 task/T53-a)",
            "- 2026-12-17 11:00 T53 진행 — 1차 구현",
        ],
        "claude-web-164": [
            "- 2026-12-17 15:00 T53 이어받음 — 시험 통과",
        ],
        "claude-web-소연": [
            "- 2026-12-14 09:30 T40 PR 올림 — 완료",
        ],
    }
    chats = {"T53": ["claude-web-163", "claude-web-165"]}
    hist = tb.task_history(tasks, merges, worklog, now=now, days=5, chats=chats)
    rows = {r["id"]: r for r in hist["rows"]}
    # 안 끝난 일은 숫자 번호 순서로 모두(T9 -> T53 -> T130), 끝난 일은 4일 전 T40 포함 · 6일 전 T30 및 날짜 없는 T10 은 빠짐
    assert [r["id"] for r in hist["rows"]] == ["T9", "T53", "T130", "T40"]
    assert hist["older_done"] == 2
    # 선행: T53(안 끝남) → 잠김, T40(완료) → 안 잠김
    assert rows["T130"]["locked_by"] == ["T53"]
    # 지나온 작업자: 중복 없이 처음 순서(일지 163 → 164, 대화 165; T40 일지 소연 → merge codex)
    assert rows["T53"]["trail"] == ["claude-web-163", "claude-web-164", "claude-web-165"]
    assert rows["T53"]["worker"] == "claude-web-164"
    assert "시험 통과" in rows["T53"]["last_news"]
    assert rows["T40"]["trail"] == ["claude-web-소연", "codex"]
    assert rows["T40"]["merge"]["number"] == 277 and rows["T40"]["merge"]["reviewer"] == "claude-web-176"


def test_parse_tasks_row_with_pipe_inside_text_reads_status_from_right():
    """12-18 T116: 할 일 글 안의 '|' 로 칸이 밀려 '끝난 기준'을 상태로 읽어 끝난 일이 '❗ 안 잡음'으로 뜸."""
    md = ("| 번호 | 할 일(체크리스트) | 고칠 파일 | 끝난 기준 | 등급·상태 |\n|---|---|---|---|---|\n"
          "| T98 | 보통 줄 | `a.py` | ①~⑤, 전체 시험 통과 | R · 완료 |\n"
          "| T116 | 표 {구간 | 조각} 나누기 | 새 `day_split.py` | ①~⑤, 전체 시험 통과 | R · 완료 |\n")
    tasks = tb.parse_tasks(md)
    assert tasks["T98"]["status"] == "R · 완료"
    assert tasks["T116"]["status"] == "R · 완료"
    assert tasks["T116"]["text"].startswith("표 {구간") and tasks["T116"]["files"] == "새 `day_split.py`"


def test_parse_tasks_grade_from_status_and_section_and_merge_refs():
    """ISSUE-143: 상태 칸 머리(R·/P·/P() 우선, 없으면 ## 절 제목 (P)/(R)/교사 PC 에서만/Codex·Antigravity 로 grade 채움."""
    md = "\n".join([
        "## ★ 큰 프로젝트 — Codex·Antigravity (교사 결정 2026-11-26)",
        "| 번호 | 맡은 작업자 | 큰 그림 | 관련 | 고칠 파일 | 상태 |",
        "|---|---|---|---|---|---|",
        "| P1 | 로컬 IDE — Antigravity | 도구 | T70 | a.js | 진행 중 — 1차 합침 |",
        "| P3 | (비어 있음) | 차시 | T87 | sites/ | 열림 |",
        "",
        "## D. 교사 PC 에서만 (P) — 교사 PC 데이터",
        "| 번호 | 할 일 | 상태 |",
        "|---|---|---|",
        "| T41 | 메모 후보 | 열림 |",
        "| T42 | R 강제 | R · 열림 |",
        "",
        "## B. 작은 기능·정리 코드 (R) — 각자 파일만",
        "| 번호 | 할 일 | 상태 |",
        "|---|---|---|",
        "| T49 | 메모 동기화 | 교사 결정 대기 |",
        "| T125 | 첫 실행 | P · T124 뒤 |",
        "| T129 | 계정 길 | P(교사 PC 크롬 프로필) · 대기 |",
        "| T124 | PC 점검 | R · 완료(2026-12-18 합침 — PR #286) |",
    ])
    tasks = tb.parse_tasks(md)
    assert tasks["P1"]["grade"] == "P" and tasks["P3"]["grade"] == "P"
    assert tasks["T41"]["grade"] == "P" and tasks["T42"]["grade"] == "R"
    assert tasks["T49"]["grade"] == "R"
    assert tasks["T125"]["grade"] == "P"
    assert tasks["T129"]["grade"] == "P" and tb.status_head(tasks["T129"]["status"]) == "대기"
    assert tasks["T124"]["grade"] == "R"

    hist = tb.task_history(
        {"T124": tasks["T124"], "T129": tasks["T129"]},
        merges=[{"at": "2026-12-18T07:41:50+09:00",
                 "subject": "merge: docs/tasks-done-t124-t128 (PR #292, 작성 claude-web-175, 합침 claude-web-175)"}],
        now="2026-12-18T12:00:00",
    )
    by_id = {r["id"]: r for r in hist["rows"]}
    assert by_id["T124"]["merge_refs"] == ["PR #292", "PR #286"]
    assert by_id["T129"]["grade"] == "P"

