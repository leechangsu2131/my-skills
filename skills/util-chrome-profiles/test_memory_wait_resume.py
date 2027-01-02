from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

import chrome_profiles as cp
import confirm_check as cc
import failure_watch
from test_auto_resume_slots import FINISHED_TEXT, _add_closed, _add_win, _setup_mgr


def _closed_candidate(mgr, sid="acct:wait@example.com"):
    key = "Profile 267"
    mgr.profiles[key] = "기다림 계정"
    mgr.profile_info[key] = {"sid": sid, "name": "기다림 계정", "folder": key}
    _add_closed(mgr, sid)
    mgr.group_of_key = lambda _key: "시험 그룹"
    mgr.is_memo = lambda _key: False
    mgr.is_claude_excluded = lambda _key: False
    return key, mgr.closed_state(key)


def test_monitor_uses_shared_deadline_and_queue_limit(qapp, tmp_path, monkeypatch):
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        key = "Profile 267"
        base = time.time()
        mgr.pending_continue[key] = base + 300.0
        mgr.launch_queue = [(key, "https://claude.ai/chat/1", True)]
        mgr.resume_session = {"active": {key}, "items": {key: {"req_at": base}}, "queue": [], "counts": {"ok": 0, "none": 0, "fail": 0}, "started_at": base}
        mgr.memory_guard = SimpleNamespace(short=False)
        original = mgr._check_pending_continue_deadlines
        called = []
        mgr._check_pending_continue_deadlines = lambda now: (called.append(now), original(now))
        for name in ("sync_windows", "_request_window_titles", "capture_some", "refresh_work", "check_pauses",
                     "auto_close_paused", "step_one_by_one", "update_pause_summary", "track_reply_seen",
                     "update_minimized", "update_render_hint", "check_restore_bubbles", "_auto_report_new_failures",
                     "log_state"):
            setattr(mgr, name, lambda *_args, **_kwargs: None)
        monkeypatch.setattr(cp, "foreground_root_window", lambda: 0)
        mgr.monitor()
        assert called
        mgr._check_pending_continue_deadlines(base + 301.0)
        assert key in mgr.pending_continue  # 5분 뒤에도 15분 대기 중
        mgr._check_pending_continue_deadlines(base + 901.0)
        assert key not in mgr.pending_continue
        assert not mgr.launch_queue
        assert not mgr._auto_resume_busy(1001.0)
        assert not mgr.busy_work()
    finally:
        mgr.close()


def test_auto_resume_defers_closed_for_memory_then_starts(qapp, tmp_path, monkeypatch):
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        key, record = _closed_candidate(mgr)
        calls, signals = [], []
        closed = []
        mgr._free_slots = lambda *args, **kwargs: closed.append((args, kwargs))
        mgr.spent_targets = lambda _now: [(key, record["url"], record)]
        mgr.spent_open_targets = lambda _now: []
        mgr.resume_spent = lambda **kw: calls.append(kw) or 1
        monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text)))
        mgr.memory_guard = SimpleNamespace(short=True)
        now = time.time()
        assert mgr._run_auto_resume(now) == 0
        assert not calls and "tried" not in record and not mgr._auto_resume_cooldown._last
        assert not mgr.launch_queue and not mgr._auto_resume_started
        assert len(closed) == 1
        assert closed[0][0] == (1,)
        assert closed[0][1]["protect_asks"] is True
        assert mgr._auto_resume_memory_wait[key] == now
        mgr.memory_guard.short = False
        assert mgr._run_auto_resume(now + 4 * 3600) == 1
        assert calls[-1]["only"] == {key}
        assert any(i == 267 and "메모리 자리 나서 이어 감" in s and "240분 기다림" in s for i, s in signals)
    finally:
        mgr.close()


def test_auto_resume_open_account_ignores_short_memory(qapp, tmp_path, monkeypatch):
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        key, record = _closed_candidate(mgr)
        mgr.spent_targets = lambda _now: []
        mgr.spent_open_targets = lambda _now: [(key, 267, record["url"], record)]
        calls = []
        mgr.resume_spent = lambda **kw: calls.append(kw) or 1
        mgr.memory_guard = SimpleNamespace(short=True)
        assert mgr._run_auto_resume(time.time()) == 1
        assert calls and calls[0]["only"] == {key}
    finally:
        mgr.close()


def test_memory_expiry_is_wait_when_auto_resume_can_continue(qapp, tmp_path, monkeypatch):
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        key, record = _closed_candidate(mgr)
        now = time.time()
        mgr.resume_session = {"active": {key}, "items": {key: {"req_at": now - 1000, "url": record["url"]}}, "queue": [], "counts": {"ok": 0, "none": 0, "fail": 0}, "started_at": now - 1000}
        mgr.pending_continue[key] = now - 1
        mgr.launch_queue = [(key, record["url"], True)]
        mgr.memory_guard = SimpleNamespace(short=True)
        mgr._auto_resume_cooldown = cp.auto_resume.Cooldown()
        mgr._auto_resume_cooldown.note(mgr.sid(key), now - 10)
        mgr._auto_resume_prev_cd = {mgr.sid(key): now - 10}
        mgr._auto_resume_started[key] = now - 100
        mgr._check_pending_continue_deadlines(now)
        assert not mgr.pending_continue and not mgr.launch_queue
        assert record.get("unopened") is True
        assert key not in mgr._auto_resume_started
        assert mgr._auto_resume_cooldown._last[mgr.sid(key)] == now - 10
        assert mgr.resume_session is None
        assert not failure_watch.active()
        assert "자리 기다림 1" in (tmp_path / "automation.log").read_text(encoding="utf-8")
        assert "못 함 0" in (tmp_path / "automation.log").read_text(encoding="utf-8")
    finally:
        mgr.close()


def test_memory_expiry_is_failure_when_auto_resume_disabled(qapp, tmp_path, monkeypatch):
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        key, record = _closed_candidate(mgr)
        now = time.time()
        mgr.cfg["auto_resume"] = False
        mgr.resume_session = {"active": {key}, "items": {key: {"req_at": now - 1000, "url": record["url"]}}, "queue": [], "counts": {"ok": 0, "none": 0, "fail": 0}, "started_at": now - 1000}
        mgr.pending_continue[key] = now - 1
        mgr.launch_queue = [(key, record["url"], True)]
        mgr.memory_guard = SimpleNamespace(short=True)
        mgr._check_pending_continue_deadlines(now)
        assert "자리 기다림" not in (tmp_path / "automation.log").read_text(encoding="utf-8")
        assert "창 자리가 안 남" in (tmp_path / "automation.log").read_text(encoding="utf-8")
    finally:
        mgr.close()


def test_memory_expiry_defers_session_queue_together(qapp, tmp_path, monkeypatch):
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        first, first_record = _closed_candidate(mgr)
        second = "Profile 268"
        second_sid = "acct:second@example.com"
        mgr.profiles[second] = "두 번째 계정"
        mgr.profile_info[second] = {"sid": second_sid, "name": "두 번째 계정", "folder": second}
        _add_closed(mgr, second_sid)
        now = time.time()
        mgr.cfg["auto_resume"] = True
        mgr.resume_session = {
            "active": {first},
            "items": {first: {"req_at": now - 1000, "url": first_record["url"]}},
            "queue": [(second, mgr.closed_state(second)["url"])],
            "counts": {"ok": 0, "none": 0, "fail": 0},
            "started_at": now - 1000,
        }
        mgr.pending_continue[first] = now - 1
        mgr.launch_queue = [(first, first_record["url"], True)]
        mgr.memory_guard = SimpleNamespace(short=True)
        mgr._check_pending_continue_deadlines(now)
        assert first_record.get("unopened") is True
        assert mgr.closed_state(second).get("unopened") is True
        assert mgr.resume_session is None
        log = (tmp_path / "automation.log").read_text(encoding="utf-8")
        assert "자리 기다림 2" in log
        assert "못 함 0" in log
    finally:
        mgr.close()


def test_issue_267_confirm_check_and_wait_log_dedup(qapp, tmp_path, monkeypatch):
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        key, _record = _closed_candidate(mgr)
        mgr._note_auto_resume_memory_wait([key], 100.0)
        mgr._note_auto_resume_memory_wait([key], 120.0)
        other = "Profile 268"
        mgr.profiles[other] = "다른 계정"
        mgr.profile_info[other] = {"sid": "acct:other@example.com", "name": "다른 계정", "folder": other}
        mgr._note_auto_resume_memory_wait([other], 130.0)
        log = (tmp_path / "automation.log").read_text(encoding="utf-8")
        assert log.count("메모리 자리 기다림 1개 (ISSUE-267)") == 2
        failure_watch.note("소진 이어서 — 기다림 계정: 열림 - · 읽힘 - · 누름/입력 - → 자리 기다림 (ISSUE-179)", [])
        assert not failure_watch.active()
        (tmp_path / "automation.log").write_text(
            "[2026-12-27 10:00:00] 메모리 자리 나서 이어 감: 계정1 · 4분 기다림\n"
            "[2026-12-27 10:00:01] 메모리 자리 만들려고 다 끝난 창 1개 닫음 → 계정1 이어 감\n",
            encoding="utf-8",
        )
        result = cc.run_checks(tmp_path, issues=[267])[0]
        assert result.status == cc.STATUS_OK and result.bad_count == 0
        assert not failure_watch.active()
    finally:
        mgr.close()


def test_memory_protected_free_slots_never_closes_ask_window(qapp, tmp_path, monkeypatch):
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        now = time.time()
        _add_win(mgr, 901, "Profile ask", FINISHED_TEXT, now - 1000)
        _add_win(mgr, 902, "Profile done", FINISHED_TEXT, now - 1000)
        mgr.profiles.update({"Profile ask": "부탁 계정", "Profile done": "끝난 계정"})
        monkeypatch.setattr(mgr, "front_target", lambda _key: True)
        monkeypatch.setattr(mgr, "judge_windows", lambda _drafts: [(901, False, "하실 일: 부탁"), (902, True, "끝남")])
        monkeypatch.setattr(cp.auto_resume, "windows_to_close", lambda *_args: [901, 902])
        monkeypatch.setattr(cp, "read_input_draft", lambda _h: "")
        closed = []
        monkeypatch.setattr(mgr, "close_now", lambda hwnds: closed.extend(hwnds))
        mgr._free_slots(1, now=now, protect_asks=True)
        assert closed == [902]
    finally:
        mgr.close()


@pytest.mark.parametrize(
    ("why", "changes"),
    [
        ("하실 일: 부탁", {}),
        ("", {"draft": "아직 쓰는 글"}),
        ("", {"streaming": True, "pending_reply": True}),
        ("", {"foreground": True}),
    ],
)
def test_memory_free_slots_keeps_asks_drafts_streaming_and_front_windows(
    qapp, tmp_path, monkeypatch, why, changes
):
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        hwnd = 910
        mgr.windows[hwnd] = {"key": "Profile protected", "folder": "Profile protected"}
        mgr.profiles["Profile protected"] = "보호 계정"
        now = time.time()
        info = {"hwnd": hwnd, "work_group": True, "finish_state": "finished",
                "finished_at": now - 2000, "draft": "", "foreground": False,
                "queued": False, "pending_reply": False, "streaming": False}
        info.update(changes)
        monkeypatch.setattr(mgr, "_window_slot_info", lambda *_args, **_kwargs: info)
        monkeypatch.setattr(mgr, "judge_windows", lambda _drafts: [(hwnd, True if why else False, why)])
        closed = []
        monkeypatch.setattr(mgr, "close_now", lambda hwnds: closed.extend(hwnds))
        mgr._free_slots(1, now=now, protect_asks=True)
        assert not closed
    finally:
        mgr.close()


def test_memory_wait_state_is_pruned_when_account_leaves_then_restarts(qapp, tmp_path, monkeypatch):
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        key, record = _closed_candidate(mgr)
        mgr.spent_targets = lambda _now: [(key, record["url"], record)]
        mgr.spent_open_targets = lambda _now: []
        mgr._free_slots = lambda *_args, **kwargs: kwargs["on_done"]([])
        mgr.memory_guard = SimpleNamespace(short=True)
        first_now = time.time()
        mgr._run_auto_resume(first_now)
        assert mgr._auto_resume_memory_wait[key] == first_now
        mgr.spent_targets = lambda _now: []
        mgr._run_auto_resume(first_now + 60)
        assert not mgr._auto_resume_memory_wait
        assert mgr._auto_resume_memory_wait_signature is None
        mgr.spent_targets = lambda _now: [(key, record["url"], record)]
        mgr._run_auto_resume(first_now + 120)
        assert mgr._auto_resume_memory_wait[key] == first_now + 120
    finally:
        mgr.close()


@pytest.fixture
def night(qapp, tmp_path, monkeypatch):
    """메모리가 모자란 밤 — 기다리는 계정 둘, 다 끝난 창 다섯. 닫기·열기만 대역이고 나머지는 진짜 길로 돈다."""
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    mgr.waiting = {}
    for n in (1, 2):
        key, sid = f"Wait {n}", f"acct:wait{n}@example.com"
        mgr.profiles[key] = f"기다림{n}"
        mgr.profile_info[key] = {"sid": sid, "name": f"기다림{n}", "folder": key, "exe": "chrome.exe"}
        _add_closed(mgr, sid)
        mgr.waiting[key] = mgr.closed_state(key)
    for n in range(5):
        mgr.profiles[f"Done {n}"] = f"끝남{n}"
        mgr.profile_info[f"Done {n}"] = {"sid": f"acct:done{n}@example.com", "name": f"끝남{n}", "folder": f"Done {n}", "exe": "chrome.exe"}
        _add_win(mgr, 900 + n, f"Done {n}", FINISHED_TEXT, time.time() - 5000 + n)
    monkeypatch.setattr(mgr, "group_of_key", lambda _k: "시험 그룹")
    monkeypatch.setattr(mgr, "is_memo", lambda _k: False)
    monkeypatch.setattr(mgr, "is_claude_excluded", lambda _k: False)
    monkeypatch.setattr(mgr, "front_target", lambda _k: True)
    monkeypatch.setattr(mgr, "judge_windows", lambda _d: [(h, True, "끝남") for h in mgr.windows])
    monkeypatch.setattr(mgr, "spent_targets", lambda *_a: [
        (k, r["url"], r) for k, r in mgr.waiting.items() if k not in {st["key"] for st in mgr.windows.values()}])
    monkeypatch.setattr(mgr, "spent_open_targets", lambda *_a: [])
    monkeypatch.setattr(mgr, "launch_next", cp.Manager.launch_next.__get__(mgr))
    monkeypatch.setattr(cp, "read_input_draft", lambda _h: "")
    monkeypatch.setattr(cp, "browser_has_window", lambda _n: True)
    monkeypatch.setattr(cp.QTimer, "singleShot", lambda *_a: None)
    mgr.memory_guard = SimpleNamespace(short=True, percent=90)
    mgr.limit = 0
    monkeypatch.setattr(mgr, "pc_limit", lambda name, default=0: mgr.limit if name == "max_windows" else default)
    mgr.closed, mgr.opened = [], []
    monkeypatch.setattr(mgr, "close_now", lambda hs: mgr.closed.extend(hs))   # 진짜처럼 목록에서는 아직 안 사라진다
    monkeypatch.setattr(cp.subprocess, "Popen", lambda args, **_k: mgr.opened.append(args[1]))
    yield mgr
    mgr.launch_queue.clear()
    mgr.pending_continue.clear()
    mgr.close()


def _vanish(mgr):
    for h in mgr.closed:
        mgr.windows.pop(h, None)


def test_closes_finished_windows_then_opens_that_many(night):
    now = time.time()
    assert night._run_auto_resume(now) == 0
    assert night.closed == [900, 901] and not night.opened   # 기다리는 둘만큼, 오래된 것부터
    night._run_auto_resume(now + 20)                         # 아직 안 사라졌으면 열지도 더 닫지도 않는다
    assert night.closed == [900, 901] and not night.opened
    _vanish(night)
    night._run_auto_resume(now + 40)
    night.launch_next()                                      # 둘째는 2.5초 뒤 타이머가 부르는 자리
    assert night.opened == ["--profile-directory=Wait 1", "--profile-directory=Wait 2"]
    assert not night._memory_pass and not night._memory_slots and not night.launch_queue


def test_opens_only_as_many_as_really_closed(night):
    now = time.time()
    night._run_auto_resume(now)
    night.windows.pop(900)                                   # 하나는 확인 창에 걸려 안 닫힘
    night._run_auto_resume(now + 20)
    night.launch_next()
    assert night.opened == ["--profile-directory=Wait 1"]
    assert "Wait 2" in night._auto_resume_memory_wait
    assert night.sid("Wait 2") not in night._auto_resume_cooldown._last and "tried" not in night.waiting["Wait 2"]


def test_window_limit_full_too_does_not_close_twice(night):
    """창 수도 꽉 찼을 때 — 닫은 창이 목록에 남아 있는 사이 또 닫거나, 닫아만 놓고 못 여는 일이 없다."""
    night.limit = 5
    now = time.time()
    for n in range(3):
        night._run_auto_resume(now + n)
    assert night.closed == [900, 901]
    _vanish(night)
    night._run_auto_resume(now + 40)
    night.launch_next()
    assert len(night.opened) == 2 and night.closed == [900, 901]


def test_open_account_goes_first_without_closing(night, monkeypatch):
    """이미 열린 계정을 이어 갈 때는 닫지 않는다 — 닫아 놓고 '바쁨'에 걸려 못 연다."""
    record = dict(night.waiting["Wait 1"])
    monkeypatch.setattr(night, "spent_open_targets", lambda *_a: [("Done 4", 904, record["url"], record)])
    seen = []
    monkeypatch.setattr(night, "resume_spent", lambda **kw: seen.append(kw["only"]) or 1)
    night._run_auto_resume(time.time())
    assert seen == [{"Done 4"}] and not night.closed


def test_manual_resume_frees_idle_slots_and_keeps_resume_order(night, monkeypatch):
    calls = []
    freed = []
    monkeypatch.setattr(night, "resume_accounts", lambda items, **kw: calls.append((items, kw)))
    monkeypatch.setattr(night, "_free_slots", lambda need, **kw: freed.append((need, kw)))
    monkeypatch.setattr(night, "update_pause_summary", lambda *_a: None)
    assert night.resume_spent(confirm=False) == 2
    assert len(freed) == 1 and freed[0][0] == 2
    assert freed[0][1]["hurry"] is True and freed[0][1]["protect_asks"] is True
    assert calls and [key for key, _url in calls[0][0]] == ["Wait 1", "Wait 2"]
    freed[0][1]["on_done"]([900])
    assert night._memory_pass == {"Wait 1"}


def test_manual_resume_skips_account_already_answering(night, monkeypatch):
    calls = []
    night.windows[900]["key"] = "Wait 1"
    night.replies[900] = {"status": "답하는 중"}
    night.memory_guard.short = False
    monkeypatch.setattr(night, "resume_accounts", lambda items, **_kw: calls.append(items))
    monkeypatch.setattr(night, "update_pause_summary", lambda *_a: None)
    assert night.resume_spent(confirm=False) == 1
    assert [[key for key, _url in items] for items in calls] == [["Wait 2"]]


def test_wake_rechecks_unpaused_accounts(qapp, tmp_path, monkeypatch):
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        checked = []
        scheduled = []
        mgr._run_auto_resume = lambda now: checked.append(now) or 0
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: scheduled.append((ms, fn)))
        mgr.on_wake()
        assert not checked and scheduled and scheduled[0][0] == 0
        scheduled[0][1]()
        assert len(checked) == 1 and checked[0] > 0
    finally:
        mgr.close()


def test_closes_at_most_three(night):
    for n in range(3, 9):
        key, sid = f"Wait {n}", f"acct:wait{n}@example.com"
        night.profile_info[key] = {"sid": sid, "name": key, "folder": key, "exe": "chrome.exe"}
        night.profiles[key] = key
        _add_closed(night, sid)
        night.waiting[key] = night.closed_state(key)
    night._run_auto_resume(time.time())
    assert night.closed == [900, 901, 902]


def test_ask_windows_stay_even_when_memory_is_short(night, monkeypatch):
    """부탁·물음이 남은 창은 메모리가 모자라도 저절로 닫지 않는다(선생님께 드린 약속). 단추로 닫을 때(261)와 다르다."""
    monkeypatch.setattr(night, "judge_windows", lambda _d: [(h, True, "하실 일: 확인해 주세요") for h in night.windows])
    monkeypatch.setattr(cp.idle_windows, "is_ask", lambda why: why.startswith("하실 일"))
    night.limit = 5
    now = time.time()
    night._run_auto_resume(now)
    assert not night.closed and not night.opened and "Wait 1" in night._auto_resume_memory_wait


def test_nothing_opens_if_teacher_takes_over_after_closing(night, monkeypatch):
    now = time.time()
    night._run_auto_resume(now)
    _vanish(night)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 1.0)
    night._run_auto_resume(now + 20)
    assert not night.opened
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 300.0)
    night._run_auto_resume(now + 400)                        # 3분이 지난 자리는 잊고 새로 비운다
    assert not night.opened and len(night.closed) > 2


def test_pass_is_for_that_account_only(night):
    night._memory_pass = {"Wait 1"}
    night.launch_queue[:] = [("Wait 2", "https://claude.ai/chat/2", True)]
    night.launch_next()
    assert not night.opened and night.launch_queue
    night.launch_queue[:] = [("Wait 1", "https://claude.ai/chat/1", True)]
    night.launch_next()
    assert night.opened == ["--profile-directory=Wait 1"] and not night._memory_pass
