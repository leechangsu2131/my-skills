"""병합되면 기다리던 계정에 알리기 (ISSUE-194)."""
import io
import json
import time

import pytest

import chrome_profiles as cp
import merge_watch as mw
from test_auto_resume_slots import CHAT_1, CHAT_2, CHAT_3, _add_win, _setup_mgr
from test_chrome_profiles_ui import qapp  # noqa: F401

WAITING = "T16 작업을 모두 완료했습니다. MR !68 올렸습니다. 다른 작업자의 검토를 기다립니다."


@pytest.mark.parametrize("text, want", [
    (WAITING, [68]),
    ("MR !68 검토 통과. MR !68 합쳐 주세요.", [68]),
    ("MR !68을 합쳤습니다.", []),
    ("MR !68 올렸습니다.\nMR !68 병합 완료했습니다.", []),
    ("다음 할 일: T20, MR !79 관련 정리", []),     # 번호만 말한 것은 기다리는 것이 아님
    ("", []),
])
def test_waiting_only_when_said_so(text, want):
    assert mw.waiting_mrs(text) == want


def test_fetch_reads_real_state_only():
    seen = []

    def opener(req, timeout):
        seen.append(req.full_url)
        return io.BytesIO(json.dumps({"state": "merged", "merged_at": "2026-12-23T08:19:36.167Z"}).encode())

    got = mw.fetch_mr("changsu423/invest", 68, opener)
    assert got["state"] == "merged" and int(got["merged_at"]) == 1798013976
    assert seen == ["https://gitlab.com/api/v4/projects/changsu423%2Finvest/merge_requests/68"]


def test_verdict():
    row = {"since": 100.0}
    assert mw.verdict(row, {"state": "merged", "merged_at": 150.0}) == "tell"
    assert mw.verdict(row, {"state": "merged", "merged_at": 50.0}) == "settled"   # 합친 뒤에 쓴 답
    assert mw.verdict(row, {"state": "opened", "merged_at": None}) == "" == mw.verdict(row, None)
    assert mw.verdict(row, {"state": "closed", "merged_at": None}) == "settled"
    assert mw.verdict({"since": 100.0, "told": True}, {"state": "merged", "merged_at": 150.0}) == "settled"


def test_memory_keeps_first_seen_over_restart(tmp_path):
    m = mw.MergeMemory(tmp_path / "s" / "m.json")
    m.note("a", "p", 1, "x", 100.0); m.save()
    again = mw.MergeMemory(tmp_path / "s" / "m.json")
    assert again.note("a", "p", 1, "x", 900.0)["since"] == 100.0
    assert again.note("a", "p", 1, "y", 900.0)["since"] == 900.0   # 새 답
    (tmp_path / "s" / "m.json").write_text("{깨짐", encoding="utf-8")
    assert mw.MergeMemory(tmp_path / "s" / "m.json").rows == {}


@pytest.fixture
def mgr(qapp, tmp_path, monkeypatch):  # noqa: F811
    m = _setup_mgr(tmp_path, monkeypatch, qapp)
    m._init_merge_watch()
    monkeypatch.setattr(m, "front_target", lambda _k: True)
    monkeypatch.setattr(m, "group_of", lambda k: "투자" if k != "Profile 9" else "옵시디언")
    for k in [f"Profile {i}" for i in range(1, 10)]:
        m.profiles.setdefault(k, k)
        m.profile_info.setdefault(k, {"exe": "chrome.exe", "folder": k, "sid": f"sid:{k}", "name": k})
    m.asked = []
    m.state = {"state": "merged", "merged_at": time.time() - 10}
    monkeypatch.setattr(mw, "check", lambda waits: {(w["project"], w["iid"]): m.state for w in waits
                                                    if not m.asked.append((w["project"], w["iid"]))})
    yield m
    m._merge_timer.stop()
    m.close()


def _queued(m):
    return [(i["queue_sid"], i.get("full") or i["text"]) for i in m.cfg["todo_items"].values() if i.get("queue_sid")]


def test_waiting_account_told_once(mgr):
    old = time.time() - 300
    mgr.cfg["todo_items"] = {}
    _add_win(mgr, 1, "Profile 1", WAITING, old, url=CHAT_1)
    _add_win(mgr, 2, "Profile 2", WAITING, old, url=CHAT_2, status="답하는 중", streaming=True)
    _add_win(mgr, 3, "Profile 3", "MR !68을 합쳤습니다. 작업을 모두 완료했습니다.", time.time(), url=CHAT_3)
    _add_win(mgr, 9, "Profile 9", WAITING, old, url=CHAT_3)
    mgr.start_merge_check()
    got = _queued(mgr)
    assert [s for s, _ in got] == [mgr.sid("Profile 1")] and "MR !68" in got[0][1] and "확인" in got[0][1]
    mgr.asked.clear()
    mgr.start_merge_check()
    assert len(_queued(mgr)) == 1 and mgr.asked == []   # 알린 뒤에는 묻지도 않음


def test_not_merged_yet_or_off_or_reader_pc(mgr):
    mgr.cfg["todo_items"] = {}
    _add_win(mgr, 1, "Profile 1", WAITING, time.time() - 300, url=CHAT_1)
    mgr.state = {"state": "opened", "merged_at": None}
    mgr.start_merge_check()
    assert _queued(mgr) == [] and mgr.asked == [("changsu423/invest", 68)]
    mgr.state = {"state": "merged", "merged_at": time.time() - 10}
    mgr.cfg["merge_notice"] = False
    mgr.start_merge_check()
    mgr.cfg["merge_notice"] = True
    mgr.writer_role = False
    mgr.start_merge_check()
    assert _queued(mgr) == [] and len(mgr.asked) == 1
    mgr.writer_role = True
    mgr.start_merge_check()
    assert len(_queued(mgr)) == 1


def test_account_started_new_work_while_asking(mgr, monkeypatch):
    mgr.cfg["todo_items"] = {}
    _add_win(mgr, 1, "Profile 1", WAITING, time.time() - 300, url=CHAT_1)

    def check(waits):
        mgr.replies[1]["status"] = "답하는 중"
        return {(w["project"], w["iid"]): mgr.state for w in waits}

    monkeypatch.setattr(mw, "check", check)
    mgr.start_merge_check()
    assert _queued(mgr) == []


def test_failed_read_tries_again(mgr, monkeypatch):
    mgr.cfg["todo_items"] = {}
    _add_win(mgr, 1, "Profile 1", WAITING, time.time() - 300, url=CHAT_1)
    monkeypatch.setattr(mw, "check", lambda _w: (_ for _ in ()).throw(RuntimeError("x")))
    mgr.start_merge_check()
    assert mgr._merge_busy is False and _queued(mgr) == []
