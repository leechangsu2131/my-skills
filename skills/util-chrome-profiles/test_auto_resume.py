import auto_resume as ar


def _win(hwnd: int, **overrides):
    base = {
        "hwnd": hwnd,
        "work_group": True,
        "finish_state": "finished",
        "finished_at": 1000.0,
        "foreground": False,
        "draft": "",
        "queued": False,
        "pending_reply": False,
        "streaming": False,
    }
    base.update(overrides)
    return base


def test_runs_when_all_ok():
    ok, reason = ar.should_run(
        on=True,
        writer=True,
        idle=60.0,
        spent=2,
        busy=False,
        need_idle=60.0,
    )
    assert ok is True
    assert reason == ""

    ok2, reason2 = ar.should_run(
        on=True,
        writer=True,
        idle=120.5,
        spent=True,
        busy=False,
        need_idle=60.0,
    )
    assert ok2 is True
    assert reason2 == ""


def test_blocked_reasons():
    cases = [
        dict(on=False, writer=True, idle=90, spent=2, busy=False, need_idle=60),
        dict(on=True, writer=False, idle=90, spent=2, busy=False, need_idle=60),
        dict(on=True, writer=True, idle=59.9, spent=2, busy=False, need_idle=60),
        dict(on=True, writer=True, idle=90, spent=0, busy=False, need_idle=60),
        dict(on=True, writer=True, idle=90, spent=False, busy=False, need_idle=60),
        dict(on=True, writer=True, idle=90, spent=2, busy=True, need_idle=60),
    ]
    reasons = []
    for kwargs in cases:
        ok, reason = ar.should_run(**kwargs)
        assert ok is False, kwargs
        assert reason, kwargs
        reasons.append(reason)
    assert len(set(reasons[:4])) == 4
    assert reasons[0] != reasons[5]


def test_cooldown_thirty_minutes_survives_restart():
    cd = ar.Cooldown()
    assert cd.ok("s1", 1000.0) is True
    assert cd.ok("", 1000.0) is False

    cd.note("s1", 1000.0)
    cd.note("", 1000.0)
    assert cd.ok("s1", 1000.0) is False
    assert cd.ok("s1", 1000.0 + 1799.0) is False
    assert cd.ok("s2", 1000.0 + 10.0) is True

    saved = cd.dump()
    assert "" not in saved

    # 매니저를 껐다 켠 뒤 30분 안이면 여전히 막힘
    restarted = ar.Cooldown()
    restarted.load(saved, 1000.0 + 1700.0)
    assert restarted.ok("s1", 1000.0 + 1799.0) is False
    assert restarted.ok("s1", 1000.0 + 1800.0) is True

    # 이미 30분 지난 기록은 불러올 때 버림
    restarted_late = ar.Cooldown()
    restarted_late.load(saved, 1000.0 + 1800.0)
    assert restarted_late.dump() == {}
    assert restarted_late.ok("s1", 1000.0 + 1800.0) is True


def test_handed_off_only_after_spent():
    claims = [
        {"sid": "175", "task_key": "my-skills:T69", "at": 900.0},
        {"sid": "176", "task_key": "my-skills:T69", "at": 1000.0},
    ]
    assert ar.handed_off("my-skills:T69", "187", 1000.0, claims) == ""

    # 같은 계정(자기 자신)이 다시 잡은 것은 손떼기가 아님
    self_claim = [{"sid": "187", "task_key": "my-skills:T69", "at": 1200.0}]
    assert ar.handed_off("my-skills:T69", "187", 1000.0, self_claim) == ""

    # 소진된 뒤에 다른 계정이 잡았으면 가장 늦게 잡은 계정 반환
    later_claims = [
        {"sid": "175", "task_key": "my-skills:T69", "at": 1100.0},
        {"sid": "178", "task_key": "my-skills:T69", "at": 1200.0},
        {"sid": "174", "task_key": "my-skills:T69", "at": 950.0},
    ]
    assert ar.handed_off("my-skills:T69", "187", 1000.0, later_claims) == "178"


def test_same_number_other_repo_not_handed_off():
    claims = [
        {"sid": "175", "task_key": "invest:T69", "at": 1200.0},
        {"sid": "176", "task_key": "T69", "at": 1300.0},
    ]
    assert ar.handed_off("my-skills:T69", "187", 1000.0, claims) == ""


def test_unknown_task_not_skipped():
    claims = [
        {"sid": "175", "task_key": "my-skills:T69", "at": 1200.0},
        {"sid": "176", "task_key": "", "at": 1300.0},
        {"sid": "177", "task_key": "my-skills:T69", "at": None},
    ]
    assert ar.handed_off("", "187", 1000.0, claims) == ""
    assert ar.handed_off("   ", "187", 1000.0, claims) == ""
    assert ar.handed_off("my-skills:T69", "", 1000.0, claims) == ""
    assert ar.handed_off("my-skills:T69", "187", None, claims) == ""
    assert ar.handed_off("my-skills:T69", "187", 1000.0, [{"sid": "177", "task_key": "my-skills:T69", "at": None}]) == ""
    assert ar.handed_off("my-skills:T69", "187", 1000.0, []) == ""


def test_closes_oldest_finished_only_as_needed():
    now = 3000.0
    windows = [
        _win(1, finished_at=2000.0),   # 1000초 지남 (세 번째로 오래됨)
        _win(2, finished_at=1000.0),   # 2000초 지남 (가장 오래됨)
        _win(3, finished_at=1500.0),   # 1500초 지남 (두 번째로 오래됨)
        _win(4, finished_at=2400.0),   # 딱 600초 (10분 안 넘음)
        _win(2, finished_at=500.0),    # 중복 hwnd 무시
    ]
    assert ar.windows_to_close(windows, 2, now) == [2, 3]
    assert ar.windows_to_close(windows, 5, now) == [2, 3, 1]


def test_never_closes_question_draft_or_unknown():
    now = 3000.0
    windows = [
        _win(1, finish_state="question"),
        _win(2, finish_state="asking"),
        _win(3, finish_state="working"),
        _win(4, draft="쓰던 글"),
        _win(5, draft=" "),
        _win(6, draft=None),
        _win(7, finished_at=None),
        _win(8, finished_at=now - 600.0),
        _win(9, work_group=False),
        _win(10, foreground=True),
        _win(11, queued=True),
        _win(12, pending_reply=True),
        _win(13, streaming=True),
        _win(0),
        _win(14, finish_state="finished", draft=""),
    ]
    assert ar.windows_to_close(windows, 10, now) == [14]


def test_no_close_when_room():
    assert ar.slots_needed(limit=0, open_count=20, waiting=5) == 0
    assert ar.slots_needed(limit=-1, open_count=20, waiting=5) == 0
    assert ar.slots_needed(limit=10, open_count=5, waiting=3) == 0
    assert ar.slots_needed(limit=10, open_count=7, waiting=3) == 0
    assert ar.slots_needed(limit=10, open_count=12, waiting=0) == 0

    assert ar.slots_needed(limit=10, open_count=8, waiting=5) == 3
    assert ar.slots_needed(limit=10, open_count=10, waiting=2) == 2
    assert ar.slots_needed(limit=10, open_count=13, waiting=2) == 5

    windows = [_win(1, finished_at=100.0)]
    assert ar.windows_to_close(windows, 0, 3000.0) == []
    assert ar.windows_to_close(windows, -2, 3000.0) == []
