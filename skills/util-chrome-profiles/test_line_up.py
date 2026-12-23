"""line_up 시험: 다음 일 줄 세우기 차례 규칙 (ISSUE-186, 조각 1)."""
from datetime import datetime

import line_up as lu


def test_max_three():
    items = {}
    now = datetime(2026, 12, 23, 10, 0)
    r1 = lu.add(items, "s1", "첫째 일", "g1", now=now)
    r2 = lu.add(items, "s1", "둘째 일", "g1", now=now)
    r3 = lu.add(items, "s1", "셋째 일", "g1", now=now)
    r4 = lu.add(items, "s1", "넷째 일", "g1", now=now)

    assert r1["ok"] and r1["no"] == 1
    assert r2["ok"] and r2["no"] == 2
    assert r3["ok"] and r3["no"] == 3
    assert not r4["ok"] and r4["why"]

    # 빈 글·빈 sid 거절
    bad_text = lu.add(items, "s2", "   ", "g1", now=now)
    bad_sid = lu.add(items, "  ", "할 일", "g1", now=now)
    assert not bad_text["ok"] and bad_text["why"]
    assert not bad_sid["ok"] and bad_sid["why"]

    # 다른 계정은 따로 3개
    other = lu.add(items, "s2", "첫째 일", "g1", now=now)
    assert other["ok"] and other["no"] == 1
    assert lu.counts(items) == {"s1": 3, "s2": 1}
    assert lu.rows(items, "") == []


def test_same_text_rejected():
    items = {}
    r1 = lu.add(items, "s1", "  알림장   글꼴 키워  ", "홈페이지")
    r2 = lu.add(items, "s1", "알림장 글꼴 키워", "홈페이지")
    r3 = lu.add(items, "s2", "알림장 글꼴 키워", "홈페이지")

    assert r1["ok"]
    assert not r2["ok"] and r2["why"]
    assert r3["ok"]

    # 300자 넘는 원문도 full 기준으로 중복 확인
    long_base = "긴지시 " * 80
    l1 = lu.add(items, "s3", long_base + "A", "홈페이지")
    l2 = lu.add(items, "s3", long_base + "A", "홈페이지")
    l3 = lu.add(items, "s3", long_base + "B", "홈페이지")
    assert l1["ok"]
    assert not l2["ok"] and l2["why"]
    assert l3["ok"]


def test_two_reads_twenty_seconds():
    w = lu.FinishWatch()
    assert w.note("s1", "https://claude.ai/chat/1", "sig-a", "finished", 100.0) is False
    assert w.note("s1", "https://claude.ai/chat/1", "sig-a", "finished", 119.9) is False
    assert w.note("s1", "https://claude.ai/chat/1", "sig-a", "finished", 120.0) is False
    assert w.note("s1", "https://claude.ai/chat/1", "sig-a", "finished", 120.1) is True
    # 다른 계정은 따로 센다
    assert w.note("s2", "https://claude.ai/chat/2", "sig-b", "finished", 121.0) is False
    assert w.note("s2", "https://claude.ai/chat/2", "sig-b", "finished", 142.0) is True


def test_changed_reply_resets():
    w = lu.FinishWatch()
    assert w.note("s1", "https://claude.ai/chat/1", "sig-a", "finished", 100) is False
    # 다른 sig 가 끼면 처음부터
    assert w.note("s1", "https://claude.ai/chat/1", "sig-b", "finished", 115) is False
    assert w.note("s1", "https://claude.ai/chat/1", "sig-b", "finished", 130) is False
    assert w.note("s1", "https://claude.ai/chat/1", "sig-b", "finished", 136) is True

    # 다른 url 이 끼면 처음부터
    assert w.note("s1", "https://claude.ai/chat/2", "sig-b", "finished", 150) is False
    assert w.note("s1", "https://claude.ai/chat/2", "sig-b", "finished", 165) is False
    assert w.note("s1", "https://claude.ai/chat/2", "sig-b", "finished", 171) is True

    # 중간에 다른 state 가 끼면 처음부터
    assert w.note("s1", "https://claude.ai/chat/2", "sig-b", "midway", 180) is False
    assert w.note("s1", "https://claude.ai/chat/2", "sig-b", "finished", 190) is False
    assert w.note("s1", "https://claude.ai/chat/2", "sig-b", "finished", 210) is False
    assert w.note("s1", "https://claude.ai/chat/2", "sig-b", "finished", 211) is True


def test_question_or_unknown_never_ready():
    w = lu.FinishWatch()
    for state in ("asking", "midway", ""):
        assert w.note("s1", "https://claude.ai/chat/1", "sig-q", state, 100) is False
        assert w.note("s1", "https://claude.ai/chat/1", "sig-q", state, 200) is False

    # 빈 sid·빈 url·빈 sig 는 준비됨이 되지 않고 이전 기록도 지운다
    assert w.note("s1", "https://claude.ai/chat/1", "sig-ok", "finished", 300) is False
    assert w.note("s1", "", "sig-ok", "finished", 330) is False
    assert w.note("s1", "https://claude.ai/chat/1", "sig-ok", "finished", 335) is False
    assert w.note("s1", "https://claude.ai/chat/1", "sig-ok", "finished", 356) is True

    assert w.note("s1", "https://claude.ai/chat/1", "", "finished", 400) is False
    assert w.note("", "https://claude.ai/chat/1", "sig-ok", "finished", 400) is False


def test_old_reply_does_not_send_next():
    items = {}
    r1 = lu.add(items, "s1", "첫째 일", "g1")
    r2 = lu.add(items, "s1", "둘째 일", "g1")
    o1 = lu.add(items, "s2", "남의 일", "g1")

    assert lu.next_to_send(items, "", "sig-1") == ""
    assert lu.next_to_send(items, "s1", "") == ""
    assert lu.next_to_send(items, "s1", "sig-1") == r1["tid"]

    assert lu.begin(items, r1["tid"], "sig-1") is True
    assert items[r1["tid"]]["state"] == "doing"
    assert items[r1["tid"]]["queue_sent_sig"] == "sig-1"
    assert items[r1["tid"]]["queue_try"] == 1
    assert items[r1["tid"]]["queue_wait"] is True

    assert lu.confirm(items, r1["tid"]) is True
    assert "queue_wait" not in items[r1["tid"]]
    assert "queue_sid" not in items[r1["tid"]]
    assert "queue_no" not in items[r1["tid"]]
    # 아직 화면이 옛 답이면 다음 것을 연달아 보내지 않음
    assert lu.next_to_send(items, "s1", "sig-1") == ""
    # 다른 계정은 영향 없음
    assert lu.next_to_send(items, "s2", "sig-1") == o1["tid"]
    # 새 답이 오면 다음 것 차례
    assert lu.next_to_send(items, "s1", "sig-2") == r2["tid"]


def test_fail_twice_stops_and_keeps_text():
    items = {}
    long_text = "아주 긴 지시 원문 " * 40 + "끝표시"
    r1 = lu.add(items, "s1", long_text, "g1")
    r2 = lu.add(items, "s1", "둘째 일", "g1")

    assert lu.begin(items, r1["tid"], "sig-1") is True
    # 첫 실패: 차례 맨 앞으로 되돌리고 queue_sent_sig 지움
    assert lu.fail(items, r1["tid"]) == "retry"
    assert items[r1["tid"]]["state"] == "todo"
    assert items[r1["tid"]]["queue_sid"] == "s1"
    assert items[r1["tid"]]["queue_no"] == 1
    assert "queue_sent_sig" not in items[r1["tid"]]
    assert "queue_wait" not in items[r1["tid"]]
    assert items[r1["tid"]]["queue_try"] == 1
    assert [tid for tid, _ in lu.rows(items, "s1")] == [r1["tid"], r2["tid"]]
    assert lu.next_to_send(items, "s1", "sig-1") == r1["tid"]

    # 두 번째 실패: 차례에서 빼 '적어 둔 일'로 남기고 원문 유지
    assert lu.begin(items, r1["tid"], "sig-1") is True
    assert items[r1["tid"]]["queue_try"] == 2
    assert lu.fail(items, r1["tid"]) == "stop"
    it = items[r1["tid"]]
    assert it["state"] == "todo"
    assert "queue_sid" not in it
    assert "queue_no" not in it
    assert "queue_sent_sig" not in it
    assert "queue_wait" not in it
    assert it["full"] == long_text
    assert it["text"]
    assert [(tid, item["queue_no"]) for tid, item in lu.rows(items, "s1")] == [(r2["tid"], 1)]


def test_unsure_after_restart_not_resent():
    items = {}
    r1 = lu.add(items, "s1", "첫째 일", "g1")
    r2 = lu.add(items, "s1", "둘째 일", "g1")

    assert lu.begin(items, r1["tid"], "sig-1") is True
    unsure_tids = lu.unsure(items)
    assert unsure_tids == [r1["tid"]]

    it1 = items[r1["tid"]]
    assert it1["state"] == "doing"
    assert "queue_wait" not in it1
    assert "queue_sid" not in it1
    assert "queue_no" not in it1
    # r1 은 다시 차례에 안 들어가고, 같은 답 sig-1 에도 r2 를 바로 안 보냄
    assert [tid for tid, _ in lu.rows(items, "s1")] == [r2["tid"]]
    assert lu.next_to_send(items, "s1", "sig-1") == ""
    assert lu.next_to_send(items, "s1", "sig-2") == r2["tid"]
    # 두 번 불러도 비어 있음
    assert lu.unsure(items) == []


def test_remove_and_move_renumber():
    items = {}
    a1 = lu.add(items, "s1", "A1", "g1")
    a2 = lu.add(items, "s1", "A2", "g1")
    a3 = lu.add(items, "s1", "A3", "g1")
    b1 = lu.add(items, "s2", "B1", "g1")
    b2 = lu.add(items, "s2", "B2", "g1")
    b3 = lu.add(items, "s2", "B3", "g1")

    # s2 가 꽉 차 있으면 move 거절하고 그대로 둠
    blocked = lu.move(items, a2["tid"], "s2")
    assert not blocked["ok"] and blocked["why"]
    assert items[a2["tid"]]["queue_sid"] == "s1"
    assert [(tid, it["queue_no"]) for tid, it in lu.rows(items, "s1")] == [
        (a1["tid"], 1), (a2["tid"], 2), (a3["tid"], 3)
    ]

    # 빈 계정으로 move 거절
    assert not lu.move(items, a2["tid"], "")["ok"]

    # s2 에서 하나를 빼면 '적어 둔 일'로 남고 번호 다시 매김
    assert lu.remove(items, b2["tid"]) is True
    assert items[b2["tid"]]["state"] == "todo"
    assert "queue_sid" not in items[b2["tid"]]
    assert "queue_no" not in items[b2["tid"]]
    assert [(tid, it["queue_no"]) for tid, it in lu.rows(items, "s2")] == [
        (b1["tid"], 1), (b3["tid"], 2)
    ]
    assert lu.remove(items, b2["tid"]) is False

    # 이제 a2 를 s2 로 옮기면 양쪽 번호 모두 다시 매김
    moved = lu.move(items, a2["tid"], "s2")
    assert moved["ok"]
    assert [(tid, it["queue_no"]) for tid, it in lu.rows(items, "s1")] == [
        (a1["tid"], 1), (a3["tid"], 2)
    ]
    assert [(tid, it["queue_no"]) for tid, it in lu.rows(items, "s2")] == [
        (b1["tid"], 1), (b3["tid"], 2), (a2["tid"], 3)
    ]
    assert lu.counts(items) == {"s1": 2, "s2": 3}
