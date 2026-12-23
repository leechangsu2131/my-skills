"""다음 계정 잇기 순수 규칙·계획기·카드 시험 (ISSUE-198)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime, timedelta

import answer_card as ac
import assign_line as al
import chain


def _accounts():
    return [
        {"key": "P1", "name": "claude-web-167", "group": "홈페이지", "state": "idle", "idle_since": 100.0, "topics": [], "titles": []},
        {"key": "P2", "name": "163", "group": "홈페이지", "state": "idle", "idle_since": 200.0, "topics": [], "titles": []},
        {"key": "P3", "name": "164", "group": "다른그룹", "state": "idle", "idle_since": 50.0, "topics": [], "titles": []},
    ]


def test_split_matches_and_ignores():
    accs = _accounts()
    acc, rest = chain.split("167 끝나면 163 검토해 줘", accs)
    assert acc is accs[0] and rest == "163 검토해 줘"

    acc2, rest2 = chain.split("claude-web-167이 끝나면, 163 검토해 줘", accs)
    assert acc2 is accs[0] and rest2 == "163 검토해 줘"

    acc3, rest3 = chain.split("163가 끝나면 정리해 줘", accs)
    assert acc3 is accs[1] and rest3 == "정리해 줘"

    # 계정이 아니거나 뒷글이 비면 None
    assert chain.split("수업 끝나면 정리해 줘", accs)[0] is None
    assert chain.split("167쪽 끝나면 정리해 줘", accs)[0] is None
    assert chain.split("167 끝나면", accs)[0] is None
    assert chain.split("167 끝나면,   ", accs)[0] is None
    assert chain.split("", accs) == (None, "")


def test_add_waiting_remove_expired():
    items = {}
    acc = _accounts()[0]
    t0 = 1_700_000_000.0

    r1 = chain.add(items, acc, "sid:P1", "sig-1", "163 첫째 일", "홈페이지", t0)
    assert r1["ok"] is True and r1["tid"] in items
    assert items[r1["tid"]]["state"] == "todo"
    assert "queue_sid" not in items[r1["tid"]]

    # 같은 앞 계정·같은 글(공백 정규화)은 거절
    dup = chain.add(items, acc, "sid:P1", "sig-1", "163   첫째 일", "홈페이지", t0 + 1)
    assert dup["ok"] is False and "이미" in dup["why"]

    r2 = chain.add(items, acc, "sid:P1", "sig-1", "163 둘째 일", "홈페이지", t0 + 10)
    r3 = chain.add(items, acc, "sid:P1", "sig-1", "163 셋째 일", "홈페이지", t0 + 20)
    assert r2["ok"] is True and r3["ok"] is True

    # 앞 계정마다 3개까지
    r4 = chain.add(items, acc, "sid:P1", "sig-1", "163 넷째 일", "홈페이지", t0 + 30)
    assert r4["ok"] is False and "3개" in r4["why"]

    # 적은 순
    assert [tid for tid, _it in chain.waiting(items)] == [r1["tid"], r2["tid"], r3["tid"]]

    # remove 는 after 만 떼고 '적어 둔 일'로 남긴다
    assert chain.remove(items, r2["tid"]) is True
    assert chain.remove(items, r2["tid"]) is False
    assert "after" not in items[r2["tid"]]
    assert items[r2["tid"]]["state"] == "todo"
    assert [tid for tid, _it in chain.waiting(items)] == [r1["tid"], r3["tid"]]

    # 24시간 넘으면 만료(after 만 떼고 '적어 둔 일'로 남김)
    assert chain.expired(items, t0 + 24 * 3600) == []
    dropped = chain.expired(items, t0 + 24 * 3600 + 1)
    assert dropped == [r1["tid"]]
    assert "after" not in items[r1["tid"]] and items[r1["tid"]]["state"] == "todo"
    assert [tid for tid, _it in chain.waiting(items)] == [r3["tid"]]


def test_turn_watch_rules():
    w = chain.TurnWatch()
    url = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"

    # 등록 때 sig 와 같으면 False
    assert w.note("t1", url, "sig-old", "finished", False, 100.0) is False
    assert w.note("t1", url, "sig-old", "finished", False, 150.0) is False

    # finished: 같은 seen 은 두 번으로 안 침, 20초 넘어야 True
    assert w.note("t1", url, "sig-new", "finished", True, 200.0) is False
    assert w.note("t1", url, "sig-new", "finished", True, 200.0) is False
    assert w.note("t1", url, "sig-new", "finished", True, 220.0) is False
    assert w.note("t1", url, "sig-new", "finished", True, 220.1) is True

    # asking / midway / '' 이면 셈을 처음부터
    assert w.note("t1", url, "sig-new", "asking", True, 225.0) is False
    assert w.note("t1", url, "sig-new", "finished", True, 230.0) is False
    assert w.note("t1", url, "sig-new", "finished", True, 250.0) is False
    assert w.note("t1", url, "sig-new", "finished", True, 251.0) is True

    # rest: 60초 넘어야 True
    assert w.note("t2", url, "sig-r", "rest", True, 100.0) is False
    assert w.note("t2", url, "sig-r", "rest", True, 160.0) is False
    assert w.note("t2", url, "sig-r", "rest", True, 160.5) is True

    # midway 로 끊기면 rest 도 처음부터
    assert w.note("t2", url, "sig-r", "midway", True, 165.0) is False
    assert w.note("t2", url, "sig-r", "rest", True, 170.0) is False
    assert w.note("t2", url, "sig-r", "rest", True, 231.0) is True


def test_compose_refs_and_group_report():
    old_ref = "MR !1 " + ("x" * 1600)
    reply_text = old_ref + " 본문 MR !10 MR !11 PR #12 MR !13 끝 " + ("가" * 650)
    prev = chain.build_prev("T101 작업", reply_text, "167", from_group="홈페이지")
    assert prev["refs"] == ["MR !11", "PR #12", "MR !13"]
    assert len(prev["report"]) == 600

    same = chain.compose("163 검토해 줘", prev, to_group="홈페이지")
    assert "(앞 일: 167 이 「T101 작업」에서 끝냄 · MR !11 · PR #12 · MR !13)" in same
    assert "앞 일의 끝 보고:" in same
    assert same.endswith("가" * 600)

    other = chain.compose("164 검토해 줘", prev, to_group="다른그룹")
    assert "(앞 일: 167 이 「T101 작업」에서 끝냄 · MR !11 · PR #12 · MR !13)" in other
    assert "앞 일의 끝 보고:" not in other

    unknown = chain.compose("검토해 줘", prev)
    assert "(앞 일: 167 이 「T101 작업」에서 끝냄" in unknown
    assert "앞 일의 끝 보고:" not in unknown

    unknown_empty = chain.compose("검토해 줘", prev, to_group="")
    assert "앞 일의 끝 보고:" not in unknown_empty


def test_assign_line_plan_chain_and_normal():
    ctx = {
        "accounts": _accounts(),
        "groups": ["홈페이지", "다른그룹"],
        "chats": [
            {"key": "P1", "group": "홈페이지", "title": "T101 화면 정리", "url": "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"},
        ],
        "last_group": "홈페이지",
        "now": 300.0,
    }
    p_explicit = al.plan("167 끝나면 163 검토해 줘", ctx)
    assert p_explicit["mode"] == "chain"
    assert p_explicit["after_key"] == "P1"
    assert p_explicit["who"] == "163"
    assert p_explicit["who_key"] == "P2"
    assert p_explicit["message"] == "163 검토해 줘"
    assert p_explicit["why"].startswith("claude-web-167 의 다음 답이 끝나면")

    # 앞 계정이 일하는 중이면 '167 끝나면'
    busy_ctx = {
        **ctx,
        "accounts": [{**a, "state": "run" if a["key"] == "P1" else "idle"} for a in _accounts()],
    }
    p_busy = al.plan("167 끝나면 검토해 줘", busy_ctx)
    assert p_busy["mode"] == "chain"
    assert p_busy["who"] == "쉬는 계정"
    assert p_busy["who_key"] == ""
    assert p_busy["why"].startswith("claude-web-167 끝나면")

    # 뒷글의 T101 대화가 앞 계정 것이면 앞 계정에게 되돌아가지 않음
    p_t101 = al.plan("167 끝나면 T101 정리해 줘", ctx)
    assert p_t101["mode"] == "chain"
    assert p_t101["who_key"] != "P1"
    assert p_t101["chat_url"] == ""

    # '수업 끝나면'은 지금과 똑같이 일반 계획
    p_normal = al.plan("수업 끝나면 정리해 줘", ctx)
    assert p_normal["mode"] == "send"
    assert p_normal["message"] == "수업 끝나면 정리해 줘"


def test_answer_card_chain_enter_twice_and_no_arrow_cycle(qapp):
    ctx = {
        "accounts": _accounts(),
        "groups": ["홈페이지", "다른그룹"],
        "chats": [],
        "last_group": "홈페이지",
        "now": 300.0,
    }
    received = []
    card = ac.AnswerCard(on_assign=lambda p: (received.append(p), {"ok": True})[1])
    try:
        card.show_assign("167 끝나면 163 검토해 줘", context=ctx)
        assert "⏳" in card.assign_where_label.text()
        assert "163" in card.assign_where_label.text()
        assert card.assign_others_label.isHidden()

        # ↑↓ 로 계정이 바뀌지 않음
        card._cycle_assign_account(1)
        assert card._assign_plan["who"] == "163"
        assert card._assign_plan["mode"] == "chain"

        # Enter 두 번 → on_assign(chain) 호출, 글 지움
        card._handle_assign_enter()
        assert card._assign_confirmed is True
        assert received == []
        card._handle_assign_enter()
        assert len(received) == 1
        assert received[0]["mode"] == "chain"
        assert received[0]["after_key"] == "P1"
        assert received[0]["message"] == "163 검토해 줘"
        assert card.assign_input.text() == ""
    finally:
        card.close()


def test_answer_card_chain_reject_keeps_input(qapp):
    ctx = {
        "accounts": _accounts(),
        "groups": ["홈페이지", "다른그룹"],
        "chats": [],
        "last_group": "홈페이지",
        "now": 300.0,
    }
    card = ac.AnswerCard(on_assign=lambda _p: {"ok": False, "why": "앞 계정마다 3개까지 잇기를 걸 수 있음"})
    try:
        card.show_assign("167 끝나면 163 검토해 줘", context=ctx)
        card._handle_assign_enter()
        card._handle_assign_enter()
        assert "3개" in card.assign_help_label.text()
        assert card.assign_input.text() == "167 끝나면 163 검토해 줘"
    finally:
        card.close()


def test_split_accepts_how_people_really_type():
    accounts = [{"key": "P1", "name": "167"}, {"key": "P2", "name": "163"}]
    for text in ("167끝나면 163 검토해 줘", "167번 끝나면 163 검토해 줘", "167번이 끝나면 163 검토해 줘",
                 "167 다 끝나면 163 검토해 줘", "167이 다 끝나면, 163 검토해 줘", "167 일 끝나면 163 검토해 줘"):
        acc, rest = chain.split(text, accounts)
        assert acc is accounts[0] and rest == "163 검토해 줘", text
    for text in ("수업끝나면 정리해 줘", "1677 끝나면 봐 줘", "T167 끝나면 봐 줘", "167 끝나면"):
        assert chain.split(text, accounts) == (None, text), text
