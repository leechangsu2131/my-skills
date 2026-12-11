"""item_links 시험: 항목 ↔ 대화 ↔ 저장소 맡김표(시험 id 말고 다른 항목도)."""
from datetime import datetime

import item_links as il

ITEMS = il.parse_items(["math-3-2-5-perf = 수학 무게, 무게", "mor-3-2-6-perf", "T58", "라운지 걷기", "", "T58 = 중복"])
NOW = datetime(2026, 12, 3, 12, 0)


def me(t):
    return {"who": "나", "text": t}


def ai(t):
    return {"who": "Claude", "text": t}


def test_parse_items():
    assert [i["key"] for i in ITEMS] == ["math-3-2-5-perf", "mor-3-2-6-perf", "T58", "라운지 걷기"]
    assert ITEMS[0]["aliases"] == ["수학 무게", "무게"]


def test_chat_items_order_title_me_claude():
    assert il.chat_items("수행평가 mor-3-2-6-perf 도덕", [me("math-3-2-5-perf 해 줘")], ITEMS) == (["mor-3-2-6-perf"], "제목")
    # 내 메시지(가장 최근에 항목이 나온 것) — Claude 가 다른 항목을 말해도
    msgs = [me("이 대화는 수학 무게 하나만"), ai("다음은 mor-3-2-6-perf 로 갈까요? mor-3-2-6-perf")]
    assert il.chat_items("", msgs, ITEMS) == (["math-3-2-5-perf"], "내 메시지")
    # 내 메시지에 항목이 없으면 Claude 답에서 가장 많이 나온 것 하나, 동점이면 모름
    assert il.chat_items("", [me("세 번째 먼저"), ai("T58 올림. T58 배포. mor-3-2-6-perf")], ITEMS) == (["T58"], "Claude 답")
    assert il.chat_items("", [ai("T58 그리고 mor-3-2-6-perf")], ITEMS) == ([], "")
    assert il.chat_items("T5 와 T580", [], ITEMS) == ([], "")   # 이름 경계


def test_remember_only_on_change_and_prunes():
    store = {"old": {"keys": ["T58"], "at": "2026-10-01 10:00"}}
    e = {"keys": ["T58"], "status": "끝남", "title": "t", "name": "164", "group": "홈"}
    assert il.remember(store, "u1", e, NOW) and "old" not in store
    assert not il.remember(store, "u1", dict(e), NOW)
    assert il.remember(store, "u1", {**e, "status": "답하는 중"}, NOW)


def test_rows_flags_with_and_without_board():
    chats = {
        "a": {"keys": ["mor-3-2-6-perf"], "name": "164", "group": "홈", "at": "2026-12-03 10:10"},
        "b": {"keys": ["mor-3-2-6-perf"], "name": "167", "group": "홈", "at": "2026-12-03 11:00"},   # 다른 창 → ⚠
        "c": {"keys": ["라운지 걷기"], "name": "163", "group": "홈", "at": "2026-12-03 09:00"},
        "d": {"keys": ["T58"], "name": "165", "group": "다른 그룹", "at": "2026-12-03 09:00"},     # 다른 그룹은 안 셈
        "e": {"keys": ["math-3-2-5-perf"], "name": "166", "group": "홈", "at": "2026-11-20 09:00"},
        "f": {"keys": ["math-3-2-5-perf"], "name": "168", "group": "홈", "at": "2026-12-03 09:00"},  # e 는 오래돼 겹침 아님
    }
    board_rows = [{"key": "T58", "tasks": [{"id": "T58", "done": True}]},
                  {"key": "math-3-2-5-perf", "tasks": [{"id": "T60", "done": False}]}]
    r = {x["key"]: x for x in il.rows(ITEMS, chats, "홈", board_rows, NOW)}
    assert r["mor-3-2-6-perf"]["flag"] == "dup" and [c["name"] for c in r["mor-3-2-6-perf"]["chats"]] == ["167", "164"]
    assert r["라운지 걷기"]["flag"] == "no_task"    # 대화엔 있고 작업표엔 없음
    assert r["T58"]["flag"] == "done"
    assert r["math-3-2-5-perf"]["flag"] == ""
    # ISSUE-087: 선생님 확인 대기 둘(같은 작업자·다른 작업자)은 겹침 아님, 진행 중인 서로 다른 작업자 둘은 겹침
    one_chat = {"a": chats["a"]}
    for tasks, flag in (
        ([{"id": "T53", "done": False, "status": "선생님", "owner": "claude-web-164"},
          {"id": "T58", "done": False, "status": "선생님", "owner": "claude-web-164"}], ""),
        ([{"id": "T58", "done": False, "status": "선생님", "owner": "claude-web-164"},
          {"id": "T62", "done": False, "status": "진행", "owner": "claude-web-165"}], ""),
        ([{"id": "T61", "done": False, "status": "진행", "owner": "claude-web-164"},
          {"id": "T62", "done": False, "status": "막힘", "owner": "claude-web-165"}], "dup"),
    ):
        r3 = {x["key"]: x for x in il.rows(ITEMS, one_chat, "홈", [{"key": "mor-3-2-6-perf", "tasks": tasks}], NOW)}
        assert r3["mor-3-2-6-perf"]["flag"] == flag, tasks
    # 저장소 없는 그룹: 대화만으로, '작업표에 없음' 은 안 띄움
    r2 = {x["key"]: x for x in il.rows(ITEMS, chats, "홈", None, NOW)}
    assert r2["라운지 걷기"]["flag"] == "" and r2["T58"]["flag"] == "none"


def test_fill_template():
    item = ITEMS[0]
    assert il.fill(il.ASSIGN_NAME, item) == "math-3-2-5-perf 수학 무게"
    assert il.fill(il.ASSIGN_NAME, ITEMS[2]) == "T58"   # 별칭 없으면 빈칸이 남지 않게
    assert il.fill("`{항목}`{별칭괄호} {{json}}", item) == "`math-3-2-5-perf` (수학 무게) {{json}}"
    assert il.fill("{별칭들}", item) == "수학 무게, 무게"


def test_assign_candidates_order():
    wins = [{"hwnd": 1, "name": "a", "status": "끝남", "rec": "continue"},
            {"hwnd": 2, "name": "b", "status": "답하는 중"},
            {"hwnd": 3, "name": "c", "status": "끝남", "rec": "new"},
            {"hwnd": 4, "name": "d", "status": "끝남", "items": ["T58"]},
            {"hwnd": 5, "name": "e", "status": "", "paused": True},
            {"hwnd": 6, "name": "f", "status": "메시지 없음"},
            {"hwnd": 7, "name": "g", "status": "내 답 필요"}]
    got = il.assign_candidates(wins)
    assert [w["hwnd"] for w in got] == [3, 6, 1, 4, 7]
    assert got[3]["why"] == "이미 T58 맡음"
