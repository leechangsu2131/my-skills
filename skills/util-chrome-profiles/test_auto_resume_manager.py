"""ISSUE-187: 실제 매니저의 예약 틱에서 저절로 이어서 조건을 확인한다."""
import json
from datetime import datetime, timedelta

import pytest

import chrome_profiles as cp
import state_log
from test_chrome_profiles_ui import _make_manager, qapp  # noqa: F401

SID = "acct:a@example.com"
KEY = "Profile 1"


@pytest.fixture
def mgr(qapp, tmp_path, monkeypatch):  # noqa: F811
    m = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(state_log, "state_dir", lambda: tmp_path / "state")
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 120)
    monkeypatch.setattr(m, "group_of_key", lambda _key: "수업 비서")
    m.writer_role = True
    m.cfg["closed_states"] = {SID: {
        "state": "interrupted", "at": (datetime.now() - timedelta(minutes=8)).isoformat(timespec="minutes"),
        "resume": (datetime.now() - timedelta(minutes=6)).isoformat(timespec="minutes"), "title": "T69 확인",
        "url": "https://claude.ai/chat/released",
    }}
    yield m
    m.close()


def _tick(mgr, monkeypatch, **busy):
    for name, value in busy.items():
        setattr(mgr, name, value)
    started = []
    monkeypatch.setattr(mgr, "resume_spent", lambda **kw: started.append(kw) or 1)
    mgr.run_spent_schedule()
    return started


def test_schedule_tick_resumes_released_account(mgr, monkeypatch):
    started = _tick(mgr, monkeypatch)
    assert started == [{"confirm": False, "only": {KEY}, "auto": True}]
    assert mgr._auto_resume_started[KEY] > 0
    assert json.loads((state_log.state_dir() / "auto_resume.json").read_text(encoding="utf-8"))[SID] > 0


def test_not_when_typing_or_not_writer_or_off(mgr, monkeypatch):
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 2)
    assert not _tick(mgr, monkeypatch)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 120)
    mgr.writer_role = False
    assert not _tick(mgr, monkeypatch)
    mgr.writer_role = True
    mgr.cfg["auto_resume"] = False
    assert not _tick(mgr, monkeypatch)


@pytest.mark.parametrize("busy", [
    {"resume_session": {"active": {KEY}}}, {"pending_continue": {KEY: 1}},
    {"launch_queue": [(KEY, "", True)]}, {"_resume_reply_watch": {KEY: {}}},
    {"_resume_typing_queue": [{"key": KEY}]}, {"_resume_typing_active": {"key": KEY}},
    {"_reply_sending": True}, {"_assign_sending": True}, {"one_by_one": {"active": True}},
])
def test_not_while_other_work_running(mgr, monkeypatch, busy):
    assert not _tick(mgr, monkeypatch, **busy)


def test_reply_already_running_is_not_opened(mgr, monkeypatch):
    mgr.windows = {77: {"key": KEY}}
    mgr.replies = {77: {"status": "답하는 중"}}
    assert not _tick(mgr, monkeypatch)


@pytest.mark.parametrize("state", ["asking", "done"])
def test_asking_and_done_not_opened(mgr, monkeypatch, state):
    mgr.cfg["closed_states"][SID]["state"] = state
    assert not _tick(mgr, monkeypatch)


def test_no_repeat_within_thirty_minutes_after_restart(mgr, monkeypatch, tmp_path):
    assert _tick(mgr, monkeypatch)
    mgr.close()
    second = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(state_log, "state_dir", lambda: tmp_path / "state")
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 120)
    monkeypatch.setattr(second, "group_of_key", lambda _key: "수업 비서")
    second.writer_role = True
    second.cfg["closed_states"] = json.loads(json.dumps(mgr.cfg["closed_states"]))
    try:
        called = []
        monkeypatch.setattr(second, "resume_spent", lambda **kw: called.append(kw) or 1)
        second.run_spent_schedule()
        assert not called
    finally:
        second.close()


def test_handed_off_account_skipped_and_logged(mgr, monkeypatch):
    at = (datetime.now() - timedelta(minutes=2)).isoformat(timespec="minutes")
    mgr.cfg["work_status"] = {
        SID: {"doing": "T69 작업", "at": (datetime.now() - timedelta(minutes=9)).isoformat(timespec="minutes")},
        "acct:b@example.com": {"doing": "T69 작업", "at": at},
    }
    monkeypatch.setattr(mgr, "local_key", lambda _sid: "Profile 2")
    logs = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    assert not _tick(mgr, monkeypatch)
    assert mgr.cfg["closed_states"][SID]["opened"]
    assert any(title == "손뗌 (ISSUE-187)" and "가 이어받음" in lines[0] and "T69" not in lines[0] for title, lines in logs)


def test_typing_user_not_forced_in_auto(mgr, monkeypatch):
    mgr._resume_force_until = 0
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 120)
    started = _tick(mgr, monkeypatch)
    assert started and mgr._resume_force_until == 0


def test_button_resume_targets_unchanged(mgr, monkeypatch):
    mgr.cfg["closed_states"]["acct:b@example.com"] = {
        "state": "asking", "at": datetime.now().isoformat(timespec="minutes"), "title": "질문",
    }
    got = []
    monkeypatch.setattr(mgr, "resume_accounts", lambda items, continue_interrupted, **kw: got.append((items, continue_interrupted, kw)))
    monkeypatch.setattr(mgr, "update_pause_summary", lambda *_: None)
    assert mgr.resume_spent(confirm=False) == 2
    assert {key for (items, _continue, _kw) in got for key, _url in items} == {KEY, "Profile 2"}
    assert all(kw.get("force", True) for _items, _continue, kw in got)


def test_confirm_signal_only_on_success(mgr, monkeypatch):
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text)))
    mgr._auto_resume_started[KEY] = cp.time.time() - 45
    mgr.resume_session = {"items": {KEY: {"done": False, "req_at": cp.time.time() - 45}}, "active": {KEY},
                          "queue": [], "counts": {"ok": 0, "none": 0, "fail": 0}, "started_at": cp.time.time() - 45}
    mgr._resume_finish(KEY, "실패")
    assert not any(issue == 187 for issue, _text in signals)
    mgr.resume_session = {"items": {KEY: {"done": False, "req_at": cp.time.time() - 45}}, "active": {KEY},
                          "queue": [], "counts": {"ok": 0, "none": 0, "fail": 0}, "started_at": cp.time.time() - 45}
    mgr._auto_resume_started[KEY] = cp.time.time() - 45
    mgr._resume_finish(KEY, "단추 누름")
    assert sum(issue == 187 for issue, _text in signals) == 1

