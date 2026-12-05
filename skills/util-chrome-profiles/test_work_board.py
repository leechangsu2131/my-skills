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
