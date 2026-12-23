"""assign_line 시험: 한 줄로 일 지정하기 계획기 (ISSUE-185, 조각 1)."""
import assign_line as al


def _acc(key, name=None, group="홈페이지", topics=(), titles=(), idle_since=1000,
         state="idle", free_at=None, open_=True):
    return {
        "key": key,
        "name": name if name is not None else key,
        "group": group,
        "topics": list(topics),
        "titles": list(titles),
        "idle_since": idle_since,
        "state": state,
        "free_at": free_at,
        "open": open_,
    }


def _ctx(accounts, groups=("홈페이지", "수업", "my-skills"), chats=(), last_group="홈페이지", now=10000):
    return {
        "accounts": list(accounts),
        "groups": list(groups),
        "chats": list(chats),
        "last_group": last_group,
        "now": now,
    }


def test_leading_account():
    accs = [
        _acc("164", idle_since=100),
        _acc("167", idle_since=5000),
        _acc("175", state="run", idle_since=9000),
    ]
    ctx = _ctx(accs)

    got = al.plan("167 글꼴 키워", ctx)
    assert got["who"] == "167"
    assert got["message"] == "글꼴 키워"
    assert got["mode"] == "send"
    assert got["where"] == "새 대화"
    assert got["guess"] is False

    # 이름을 직접 쓴 계정이 일하는 중이어도 그대로 고르고 why 에 '일하는 중'
    busy = al.plan("175 글꼴 키워", ctx)
    assert busy["who"] == "175"
    assert busy["message"] == "글꼴 키워"
    assert "일하는 중" in busy["why"]

    # 그룹 + 계정 겹쳐 쓰기
    combo = al.plan("홈페이지 167 글꼴 키워", ctx)
    assert combo["group"] == "홈페이지"
    assert combo["who"] == "167"
    assert combo["message"] == "글꼴 키워"
    assert combo["guess"] is False


def test_number_word_is_not_account():
    accs = [
        _acc("2", idle_since=9000),
        _acc("3", idle_since=8000),
        _acc("167", idle_since=7000),
        _acc("182", idle_since=1000),
    ]
    ctx = _ctx(accs)

    for text in ("3학년 수학 문제", "2단원 정리해 줘", "167쪽 오타 고쳐"):
        got = al.plan(text, ctx)
        assert got["message"] == text
        assert got["who"] == "182"


def test_together_and_later():
    accs = [_acc("167", idle_since=5000), _acc("182", idle_since=1000)]
    ctx = _ctx(accs)

    t1 = al.plan("같이 167 글꼴 키워", ctx)
    assert t1["mode"] == "together"
    assert t1["who"] == "167"
    assert t1["message"] == "글꼴 키워"

    t2 = al.plan("167 같이 글꼴 키워", ctx)
    assert t2["mode"] == "together"
    assert t2["who"] == "167"
    assert t2["message"] == "글꼴 키워"

    later = al.plan("나중에 알림장 수정", ctx)
    assert later["mode"] == "later"
    assert later["message"] == "알림장 수정"
    assert later["where"] == "적어 두기"


def test_continue_same_task_chat():
    accs = [_acc("164", idle_since=100), _acc("167", idle_since=9000)]
    chats = [
        {"key": "167", "title": "[T69] 알림장 글꼴 개선", "url": "https://claude.ai/chat/t69"},
        {"key": "164", "title": "PR12 검토", "url": "https://claude.ai/chat/pr12"},
    ]
    ctx = _ctx(accs, chats=chats)

    got = al.plan("T69 마저 해", ctx)
    assert got["who"] == "167"
    assert got["where"] == "하던 대화"
    assert got["chat_url"] == "https://claude.ai/chat/t69"
    assert got["item_key"] == "T69"

    got_mr = al.plan("MR80 확인해 줘", _ctx(accs, chats=[
        {"key": "164", "title": "MR80 배포 점검", "url": "https://claude.ai/chat/mr80"},
    ]))
    assert got_mr["where"] == "하던 대화"
    assert got_mr["chat_url"] == "https://claude.ai/chat/mr80"
    assert got_mr["item_key"] == "MR80"

    got_pr = al.plan("PR12를 머지해", ctx)
    assert got_pr["where"] == "하던 대화"
    assert got_pr["chat_url"] == "https://claude.ai/chat/pr12"
    assert got_pr["item_key"] == "PR12"


def test_task_number_exact():
    accs = [_acc("164", idle_since=100), _acc("167", idle_since=9000)]
    chats = [{"key": "167", "title": "T69 글꼴 키우기", "url": "https://claude.ai/chat/t69"}]
    ctx = _ctx(accs, chats=chats)

    got = al.plan("T6 마저 해", ctx)
    assert got["item_key"] == "T6"
    assert got["where"] == "새 대화"
    assert got["chat_url"] == ""
    assert got["who"] == "164"


def test_topic_beats_longest_idle():
    accs = [
        _acc("164", idle_since=100, topics=["급식"]),
        _acc("175", idle_since=5000, titles=["알림장 글꼴 정비"]),
        _acc("182", idle_since=8000, topics=["알림장"]),
        _acc("183", idle_since=2000),
    ]
    ctx = _ctx(accs)

    got = al.plan("알림장을 조금 키워 줘", ctx)
    assert got["who"] == "182"
    assert "알림장" in got["why"]
    assert got["others"] == ["175", "164", "183"]


def test_busy_not_picked():
    accs = [
        _acc("164", state="run", idle_since=10, topics=["알림장"]),
        _acc("165", state="ask", idle_since=20, topics=["알림장"]),
        _acc("166", state="paused", idle_since=30, topics=["알림장"]),
        _acc("175", state="idle", idle_since=8000),
    ]
    ctx = _ctx(accs)

    got = al.plan("알림장 글꼴 키워", ctx)
    assert got["who"] == "175"
    assert got["others"] == []


def test_no_idle_account():
    accs = [
        _acc("164", state="run", free_at=13600),
        _acc("165", state="paused", free_at=11800),
        _acc("166", state="ask", free_at=None),
    ]
    ctx = _ctx(accs, now=10000)

    got = al.plan("알림장 고쳐 줘", ctx)
    assert got["who"] == ""
    assert "지금은 쉬는 계정 없음" in got["why"]
    assert "165" in got["why"]
    assert got["others"] == []


def test_group_guess_marked():
    accs = [
        _acc("164", group="수업", topics=["수학", "분수"], idle_since=100),
        _acc("167", group="홈페이지", topics=["알림장"], idle_since=5000),
    ]
    ctx = _ctx(accs, last_group="홈페이지")

    # 낱말이 가장 많이 맞는 그룹으로 짐작
    by_word = al.plan("수학 분수 연습지", ctx)
    assert by_word["group"] == "수업"
    assert by_word["who"] == "164"
    assert by_word["guess"] is True
    assert "짐작" in by_word["why"]

    # 맞는 낱말이 없으면 last_group 으로 짐작
    by_last = al.plan("이거 좀 봐 줘", ctx)
    assert by_last["group"] == "홈페이지"
    assert by_last["who"] == "167"
    assert by_last["guess"] is True
    assert "짐작" in by_last["why"]

    # 그룹 이름을 앞에 쓰면 짐작 아님
    explicit = al.plan("수업 이거 좀 봐 줘", ctx)
    assert explicit["group"] == "수업"
    assert explicit["guess"] is False
    assert "짐작" not in explicit["why"]


def test_empty_text():
    ctx = _ctx([_acc("164")])
    assert al.plan("", ctx) is None
    assert al.plan("   ", ctx) is None
    assert al.plan("\n\t", ctx) is None
    assert al.plan("같이", ctx) is None
    assert al.plan("164", ctx) is None
