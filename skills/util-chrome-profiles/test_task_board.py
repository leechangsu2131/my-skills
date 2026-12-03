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
