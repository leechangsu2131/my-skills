import json

import send_queue as sq


def test_three_in_order_once_each():
    q = sq.SendQueue()
    assert q.add("https://claude.ai/chat/1", 101, "k1", "계정1", "첫 답", now=10)
    assert q.add("https://claude.ai/chat/2", 102, "k2", "계정2", "둘째 답", now=11)
    assert q.add("https://claude.ai/chat/3", 103, "k3", "계정3", "셋째 답", now=12)
    assert q.waiting_urls() == [
        "https://claude.ai/chat/1",
        "https://claude.ai/chat/2",
        "https://claude.ai/chat/3",
    ]

    sent = []
    t = 20
    while True:
        item = q.next_ready(now=t, idle_seconds=3, composing=False)
        if item is None:
            break
        # 하나가 보내는 중이면 다음 것은 안 나옴
        assert q.next_ready(now=t + 1, idle_seconds=10, composing=False) is None
        sent.append((item.url, item.text))
        assert q.done(item.url, True, "", now=t + 1) == "sent"
        t += 2

    assert sent == [
        ("https://claude.ai/chat/1", "첫 답"),
        ("https://claude.ai/chat/2", "둘째 답"),
        ("https://claude.ai/chat/3", "셋째 답"),
    ]
    assert q.waiting_urls() == []


def test_waits_while_composing():
    q = sq.SendQueue()
    assert q.add("https://claude.ai/chat/1", 101, "k1", "계정1", "보낼 글", now=0)

    # 글을 쓰는 중이면 손을 떼었어도 기다린다
    assert q.next_ready(now=10, idle_seconds=5, composing=True) is None
    # 손 뗀 지 3초 미만이면 기다린다
    assert q.next_ready(now=10, idle_seconds=2.9, composing=False) is None
    assert q.waiting_urls() == ["https://claude.ai/chat/1"]

    item = q.next_ready(now=10, idle_seconds=3, composing=False)
    assert item is not None and item.text == "보낼 글"


def test_not_dropped_after_60_seconds():
    q = sq.SendQueue()
    assert q.add("https://claude.ai/chat/1", 101, "k1", "계정1", "오래 기다린 답", now=0)

    assert q.expire(now=60) == []
    assert q.expire(now=61) == []
    assert q.expire(now=1199) == []
    assert q.waiting_urls() == ["https://claude.ai/chat/1"]

    item = q.next_ready(now=1199, idle_seconds=3, composing=False)
    assert item is not None and item.text == "오래 기다린 답"


def test_expire_keeps_text():
    q = sq.SendQueue()
    url = "https://claude.ai/chat/expire"
    assert q.add(url, 101, "k1", "계정1", "잃으면 안 되는 글\n둘째 줄", now=100)

    expired = q.expire(now=100 + sq.EXPIRE_SECONDS)
    assert len(expired) == 1 and expired[0].url == url
    assert q.waiting_urls() == []
    assert q.next_ready(now=100 + sq.EXPIRE_SECONDS, idle_seconds=10, composing=False) is None

    saved = q.take_failed(url)
    assert saved is not None
    assert saved.text == "잃으면 안 되는 글\n둘째 줄"
    assert "30분" in saved.why
    assert q.take_failed(url) is None


def test_same_chat_twice_rejected():
    q = sq.SendQueue()
    url = "https://claude.ai/chat/dup"
    assert q.add(url, 101, "k1", "계정1", "첫 글", now=0) is True
    assert q.add(url, 101, "k1", "계정1", "둘째 글", now=1) is False
    assert q.add(url, 101, "k1", "계정1", "", now=1) is False
    assert q.add("https://claude.ai/chat/empty", 102, "k2", "계정2", "   \n\t ", now=1) is False
    assert q.add("", 102, "k2", "계정2", "글", now=1) is False

    # 보내는 중에도 같은 대화는 거절
    item = q.next_ready(now=2, idle_seconds=3, composing=False)
    assert item is not None and item.text == "첫 글"
    assert q.add(url, 101, "k1", "계정1", "중복 글", now=2) is False

    assert q.done(url, True, "", now=3) == "sent"
    # 보낸 뒤에는 새 답을 넣을 수 있다
    assert q.add(url, 101, "k1", "계정1", "새 답", now=4) is True


def test_streaming_retries_later():
    q = sq.SendQueue()
    url1 = "https://claude.ai/chat/stream"
    url2 = "https://claude.ai/chat/other"
    assert q.add(url1, 101, "k1", "계정1", "잠시 뒤 보낼 답", now=100)
    assert q.add(url2, 102, "k2", "계정2", "바로 보낼 답", now=101)

    first = q.next_ready(now=101, idle_seconds=3, composing=False)
    assert first is not None and first.url == url1
    assert q.done(url1, False, "답하는 중", now=101) == "retry"
    assert url1 in q.waiting_urls()

    # 다른 대화가 먼저 나가는 것은 막지 않음
    second = q.next_ready(now=102, idle_seconds=3, composing=False)
    assert second is not None and second.url == url2
    assert q.done(url2, True, "", now=103) == "sent"

    # 30초 전에는 다시 시도하지 않음
    assert q.next_ready(now=130, idle_seconds=3, composing=False) is None
    # 30초가 지나면 다시 시도하고, 일반 실패 횟수에 들지 않음
    retry = q.next_ready(now=131, idle_seconds=3, composing=False)
    assert retry is not None and retry.url == url1 and retry.attempts == 0
    assert q.done(url1, False, "답하는 중", now=131) == "retry"
    assert url1 in q.waiting_urls()
    assert q.take_failed(url1) is None


def test_two_failures_then_failed():
    q = sq.SendQueue()
    url = "https://claude.ai/chat/fail"
    assert q.add(url, 101, "k1", "계정1", "실패할 답", now=0)

    item = q.next_ready(now=0, idle_seconds=3, composing=False)
    assert item is not None
    assert q.done(url, False, "창 없음", now=1) == "retry"
    assert q.waiting_urls() == [url]
    assert q.take_failed(url) is None

    item = q.next_ready(now=2, idle_seconds=3, composing=False)
    assert item is not None
    assert q.done(url, False, "주소 바뀜", now=3) == "failed"
    assert q.waiting_urls() == []

    saved = q.take_failed(url)
    assert saved is not None
    assert saved.text == "실패할 답"
    assert saved.why == "주소 바뀜"
    assert saved.failed_at == 3


def test_json_round_trip():
    q = sq.SendQueue()
    old_url = "https://claude.ai/chat/old"
    fresh_url = "https://claude.ai/chat/fresh"
    failed_url = "https://claude.ai/chat/failed"
    assert q.add(old_url, 1, "k1", "계정1", "오래된 글", now=0)
    assert q.add(fresh_url, 2, "k2", "계정2", "남은 글", now=1000)
    assert q.add(failed_url, 3, "k3", "계정3", "실패했던 글", now=1000)

    # fresh 를 보내는 중으로 만들고 failed 는 두 번 실패시켜 둔다
    picked = q.next_ready(now=1000, idle_seconds=3, composing=False)
    assert picked is not None and picked.url == old_url
    q.done(old_url, False, "답하는 중", now=1000)

    picked = q.next_ready(now=1001, idle_seconds=3, composing=False)
    assert picked is not None and picked.url == fresh_url

    # JSON 문자열 왕복(UTF-8 한글 보존)
    dumped = json.loads(json.dumps(q.to_json(), ensure_ascii=False))
    restored = sq.SendQueue.from_json(dumped, now=sq.EXPIRE_SECONDS)

    # 30분 지난 old 는 failed 로 이동, 글 보존
    assert old_url not in restored.waiting_urls()
    old_failed = restored.take_failed(old_url)
    assert old_failed is not None and old_failed.text == "오래된 글"

    # fresh 는 진행 중 표시 없이 다시 보낼 수 있음
    assert restored.waiting_urls() == [fresh_url, failed_url]
    again = restored.next_ready(now=sq.EXPIRE_SECONDS, idle_seconds=3, composing=False)
    assert again is not None and again.url == fresh_url and again.text == "남은 글"

    # 이미 failed 에 있던 글도 왕복 유지
    q2 = sq.SendQueue()
    q2.add(failed_url, 3, "k3", "계정3", "실패했던 글", now=10)
    q2.next_ready(now=10, idle_seconds=3, composing=False)
    q2.done(failed_url, False, "실패1", now=11)
    q2.next_ready(now=12, idle_seconds=3, composing=False)
    q2.done(failed_url, False, "실패2", now=13)
    dumped2 = json.loads(json.dumps(q2.to_json(), ensure_ascii=False))
    restored2 = sq.SendQueue.from_json(dumped2, now=20)
    assert restored2.waiting_urls() == []
    got = restored2.take_failed(failed_url)
    assert got is not None and got.text == "실패했던 글" and got.why == "실패2"

    # 깨진 입력에서도 죽지 않음
    empty = sq.SendQueue.from_json(None, now=0)
    assert empty.waiting_urls() == []


def test_quiet_item_waits_longer_but_direct_answer_does_not():
    """ISSUE-202: 직접 쓴 답은 3초, 시킨 일은 20초 — 앞에 선 시킨 일이 직접 쓴 답을 막지 않는다."""
    q = sq.SendQueue()
    assigned, answer = "https://claude.ai/chat/assigned", "https://claude.ai/chat/answer"
    assert q.add(assigned, 1, "k1", "계정1", "시킨 일", now=0)
    assert q.add(answer, 2, "k2", "계정2", "직접 쓴 답", now=1)
    quiet = frozenset({assigned})
    assert q.next_ready(now=5, idle_seconds=3, composing=False, quiet_urls=quiet).url == answer
    assert q.done(answer, True, "", now=6) == "sent"
    assert q.next_ready(now=20, idle_seconds=19.9, composing=False, quiet_urls=quiet) is None
    assert q.next_ready(now=21, idle_seconds=20, composing=False, quiet_urls=quiet).url == assigned
