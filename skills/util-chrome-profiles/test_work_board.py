"""ISSUE-069: 작업판 상태 줄 · 할 일 목록."""
from datetime import datetime, timedelta

import work_board as wb


def test_parse_status_line_variants():
    text = "작업을 마쳤습니다.\n\n**[상태]** 하는 일: 매매일지 정리 / 끝낸 것: 11월분 입력 / 다음: 12월분 / 막힘: 없음"
    assert wb.parse_status(text) == {"doing": "매매일지 정리", "done": "11월분 입력", "next": "12월분", "blocked": ""}
    # 마지막 줄이 이김, | 구분, 빠진 칸은 빈칸, 주소 속 / 는 안 자름
    text = "[상태] 하는 일: 옛것\n…\n> [상태] 하는일: 홈페이지 https://a.b/c | 막힘: 로그인 필요"
    assert wb.parse_status(text) == {"doing": "홈페이지 https://a.b/c", "done": "", "next": "", "blocked": "로그인 필요"}
    assert wb.parse_status("상태 줄 없음") is None
    assert wb.parse_status("[상태] 아무 말") is None
    assert wb.STATUS_HINT.splitlines()[-1].startswith("[상태]")
    assert wb.parse_status(wb.STATUS_HINT) == {"doing": "", "done": "", "next": "", "blocked": ""}   # 틀 그대로는 빈칸


def test_todo_add_assign_auto_done_and_view():
    now = datetime(2026, 12, 6, 10, 0)
    items = {}
    a = wb.add_todo(items, "  12월   매매일지 입력 ", "투자", now=now)
    assert a["text"] == "12월 매매일지 입력" and a["state"] == "todo"
    tid = next(iter(items))
    b_id = (wb.add_todo(items, "게시판 옮기기", "홈페이지", now=now), list(items)[-1])[1]
    assert wb.set_state(items, tid, "doing", sid="acct:171", now=now)
    assert wb.auto_done(items, "acct:999", {"done": "12월 매매일지 입력"}) == []          # 다른 작업자
    assert wb.auto_done(items, "acct:171", {"done": "11월분"}) == []
    assert wb.auto_done(items, "acct:171", {"done": "12월 매매일지입력 끝냄"}, now=now) == [tid]   # 띄어쓰기 달라도
    view = wb.todo_view(items, {"acct:171": "171"}, now=now)
    assert [r["state"] for r in view] == ["todo", "done"] and view[1]["who"] == "171"
    assert wb.todo_view(items, now=now + timedelta(days=4))[-1]["state"] == "todo"        # 끝난 지 3일 지나면 안 보임
    assert not wb.prune(items, now + timedelta(days=5)) and wb.prune(items, now + timedelta(days=15))
    assert list(items) == [b_id]
    assert wb.set_state(items, b_id, "del") and items == {}
    assert not wb.set_state(items, "없음", "done")


def test_task_tab_rows_merges_history_and_todos_and_sorts():
    now = datetime(2026, 12, 18, 19, 30)
    group = {
        "name": "홈페이지",
        "cards": [
            {"key": "Profile 163", "sid": "acct:163", "hwnd": 11, "name": "163", "worker": "claude-web-163",
             "kind": "run", "work": {"doing": "T59 수학 수행"}},
            {"key": "Profile 164", "sid": "acct:164", "hwnd": 12, "name": "164", "worker": "claude-web-164",
             "kind": "ask", "work": {"doing": "T53 도덕 수행"}},
            {"key": "Profile 178", "sid": "acct:178", "hwnd": 0, "name": "178", "worker": "",
             "kind": "idle", "work": {"doing": ""}},
        ],
    }
    history = {
        "group": "홈페이지",
        "older_done": 2,
        "rows": [
            {"id": "T59", "title": "수학 수행평가", "status": "진행", "status_head": "진행", "done": False,
             "worker": "claude-web-163", "trail": ["claude-web-163"], "merge": None, "last_news": "옛 소식", "locked_by": []},
            {"id": "T53", "title": "도덕 수행평가", "status": "선생님", "status_head": "선생님", "done": False,
             "worker": "claude-web-164", "trail": ["claude-web-164"], "merge": None, "last_news": "", "locked_by": []},
            {"id": "T60", "title": "아무도 안 잡은 일", "status": "열림", "status_head": "열림", "done": False,
             "worker": "", "trail": [], "merge": None, "last_news": "", "locked_by": []},
            {"id": "T61", "title": "잠긴 일 🔒T60", "status": "열림", "status_head": "열림", "done": False,
             "worker": "", "trail": [], "merge": None, "last_news": "", "locked_by": ["T60"]},
            {"id": "T40", "title": "먼저 끝남", "status": "완료", "status_head": "완료", "done": True, "done_at": "2026-12-16",
             "worker": "claude-web-163", "trail": ["claude-web-163"],
             "merge": {"merger": "claude-web-176", "authors": ["claude-web-163"], "at": "2026-12-16T09:15:00+09:00"},
             "last_news": "", "locked_by": []},
            {"id": "T42", "title": "방금 끝남", "status": "완료", "status_head": "완료", "done": True, "done_at": "2026-12-18",
             "worker": "claude-web-164", "trail": ["claude-web-164"],
             "merge": {"merger": "", "authors": ["claude-web-소연긴이름입니다"], "at": "2026-12-18T18:45:00+09:00"},
             "last_news": "", "locked_by": []},
            {"id": "T30", "title": "6일 전 끝남", "status": "완료", "status_head": "완료", "done": True, "done_at": "2026-12-12",
             "worker": "163", "trail": [], "merge": {"merger": "176", "at": "2026-12-12T10:00:00+09:00"},
             "last_news": "", "locked_by": []},
        ],
    }
    todos = [
        {"id": "t1", "group": "홈페이지", "text": "T59 수학", "state": "doing", "who": "163새", "key": "Profile 163",
         "hwnd": 11, "news": "시험 통과", "kind": "run"},
        {"id": "t2", "group": "홈페이지", "text": "투자사고", "state": "todo", "who": "", "key": "", "hwnd": 0},
        {"id": "t3", "group": "홈페이지", "text": "MR50 검토 요청", "state": "todo", "who": "", "key": "", "hwnd": 0},
        {"id": "t4", "group": "다른그룹", "text": "T99 남의 일", "state": "todo", "who": ""},
    ]

    res = wb.task_tab_rows(group, todos, history, now=now)
    # 일 없는 계정은 open 에 안 들어가고 idle_accounts 로
    assert res["idle_accounts"] == ["178"]
    assert all("178" not in r["text"] for r in res["open"])

    # 같은 T59 작업표+맡김표 → 한 줄, 작업표 제목 + 맡김표 잡은 사람·소식
    t59_rows = [r for r in res["open"] if r["no"] == "T59"]
    assert len(t59_rows) == 1
    assert t59_rows[0]["title"] == "수학 수행평가"
    assert t59_rows[0]["who"] == "163새"
    assert t59_rows[0]["news"] == "시험 통과"
    assert t59_rows[0]["key"] == "Profile 163"

    # 작업표에만 있는 일(T60) → ❗ 안 잡음, who=""
    t60 = next(r for r in res["open"] if r["no"] == "T60")
    assert t60["who"] == "" and t60["unassigned"] is True and "❗ 안 잡음" in t60["text"]

    # T 번호 없는 맡김표 일(투자사고·MR50 검토 요청)도 줄로
    titles = [r["title"] for r in res["open"]]
    assert "투자사고" in titles and "MR50 검토 요청" in titles
    assert "T99 남의 일" not in " ".join(titles)

    # 정렬: 선생님이 할 것(❓ T53 · 🔍 MR50) → 답하는 중(✍ T59) → ❗ 안 잡음(T60 → 투자사고) → 🔒 잠김(T61)
    open_keys = [(r["no"] or r["title"], r["icon"]) for r in res["open"]]
    assert open_keys == [
        ("T53", "❓"),
        ("MR50 검토 요청", "🔍"),
        ("T59", "✍"),
        ("T60", "❗"),
        ("투자사고", "❗"),
        ("T61", "🔒"),
    ]

    # done: 최근 것 먼저(T42 -> T40), 6일 전(T30) 제외되어 older_done 에 +1, 누가 = 합친 사람/작성자
    assert [r["no"] for r in res["done"]] == ["T42", "T40"]
    assert res["done"][0]["who"] == "소연긴이름입"   # 6자
    assert "12-18 18:45" in res["done"][0]["text"]
    assert res["done"][1]["who"] == "176" and "✅ 176" in res["done"][1]["text"]
    assert "12-16 09:15" in res["done"][1]["text"]
    assert res["older_done"] == 3


def test_task_tab_rows_done_five_day_boundary():
    now = datetime(2026, 12, 18, 12, 0)
    history = {
        "group": "g",
        "older_done": 0,
        "rows": [
            {"id": "T1", "title": "딱 5일", "status": "완료", "done": True, "done_at": "2026-12-13",
             "merge": {"merger": "176", "at": "2026-12-13T12:00:00"}, "worker": "163"},
            {"id": "T2", "title": "5일 1분 지남", "status": "완료", "done": True, "done_at": "2026-12-13",
             "merge": {"merger": "176", "at": "2026-12-13T11:59:00"}, "worker": "163"},
        ],
    }
    res = wb.task_tab_rows({"name": "g", "cards": []}, [], history, now=now)
    assert [r["no"] for r in res["done"]] == ["T1"]
    assert res["older_done"] == 1

