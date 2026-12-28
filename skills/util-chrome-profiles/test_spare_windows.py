"""다 쓴 창 한 번에 닫기 · 이어서 할 때 닫으면서 열기 (ISSUE-190)."""
import time

import pytest

import chrome_profiles as cp
import idle_windows
from test_auto_resume_slots import (ASKING_TEXT, CHAT_1, CHAT_2, CHAT_3, FINISHED_TEXT, _add_win, _setup_mgr)
from test_chrome_profiles_ui import qapp  # noqa: F401

@pytest.fixture
def mgr(qapp, tmp_path, monkeypatch):  # noqa: F811
    m = _setup_mgr(tmp_path, monkeypatch, qapp)
    m.closed = []
    monkeypatch.setattr(m, "front_target", lambda k: k != "개인")
    monkeypatch.setattr(m, "close_now", lambda hs: (m.closed.extend(hs), [m.windows.pop(h, None) for h in hs]))
    monkeypatch.setattr(cp, "read_input_draft", lambda h: m.drafts.get(h, ""))
    m.drafts = {}
    for k in ["개인"] + [f"Profile {i}" for i in range(1, 15)]:
        m.profiles.setdefault(k, k)
        m.profile_info.setdefault(k, {"exe": "chrome.exe", "folder": k, "sid": f"sid:{k}", "name": k})
    yield m
    m.close()


def _fill(m, monkeypatch):
    old = time.time() - 300
    _add_win(m, 1, "Profile 1", FINISHED_TEXT, old, url=CHAT_1)
    _add_win(m, 2, "Profile 2", ASKING_TEXT, old, url=CHAT_2, status="내 답 필요")
    _add_win(m, 3, "Profile 3", "하는 중", old, url=CHAT_3, status="답하는 중", streaming=True)
    _add_win(m, 4, "개인", FINISHED_TEXT, old, url=CHAT_3)
    _add_win(m, 5, "Profile 5", "일부", old, url=CHAT_3, who="나")
    monkeypatch.setattr(m, "paused_windows", lambda *_: [h for h in (5,) if h in m.windows])


def _press(m, monkeypatch, how="pick"):
    """묻는 창 대역 — 처음 체크된 것('pick') / 모두('all') / 물음도('asks') / 취소('')."""
    seen = []

    def choose(rows, every):
        seen.append((rows, every))
        picked = [h for h, _n, close, why in rows if close or (how == "asks" and idle_windows.is_ask(why))]
        return ("pick" if how == "asks" else how), picked if how in ("pick", "asks") else []
    monkeypatch.setattr(m, "_ask_close_choice", choose)
    return seen


def _why(seen):
    return {h: why for h, _n, _c, why in seen[0][0]}


def test_one_press_closes_paused_and_finished_only(mgr, monkeypatch):
    _fill(mgr, monkeypatch)
    seen = _press(mgr, monkeypatch)
    mgr.close_spare_windows()
    assert sorted(mgr.closed) == [1, 5]
    assert sorted(seen[0][1]) == [1, 2, 3, 5]   # 개인 창은 '모두'에도 없음
    assert _why(seen)[3] == "일하는 중" and idle_windows.is_ask(_why(seen)[2])
    assert mgr.cfg["closed_states"]   # 일시 중지 창은 풀리면 이어 갈 수 있게 적음
    assert mgr._spare_busy is False


def test_draft_or_unreadable_kept_and_cancel_closes_nothing(mgr, monkeypatch):
    _fill(mgr, monkeypatch)
    _add_win(mgr, 6, "Profile 6", FINISHED_TEXT, time.time() - 300, url=CHAT_3)
    mgr.drafts = {1: "쓰던 글", 6: None}
    seen = _press(mgr, monkeypatch, "")
    mgr.close_spare_windows()
    assert [h for h, _n, close, _w in seen[0][0] if close] == [5]
    assert _why(seen)[1] == "쓰던 글 있음" and _why(seen)[6] == "못 읽음"
    assert mgr.closed == []
    assert mgr.spare_count() == 1   # 방금 읽은 쓰던 글·못 읽은 창은 단추의 수에서도 빠짐


def test_all_choice_closes_every_work_window(mgr, monkeypatch):
    _fill(mgr, monkeypatch)
    _press(mgr, monkeypatch, "all")
    mgr.close_spare_windows()
    assert sorted(mgr.closed) == [1, 2, 3, 5]


def test_checking_asks_keeps_working_draft_unreadable(mgr, monkeypatch):
    _fill(mgr, monkeypatch)
    for h in (6, 7):
        _add_win(mgr, h, f"Profile {h}", ASKING_TEXT, time.time() - 300, url=CHAT_3, status="내 답 필요")
    mgr.drafts = {6: "쓰던 답", 7: None}
    _press(mgr, monkeypatch, "asks")
    mgr.close_spare_windows()
    assert sorted(mgr.closed) == [1, 2, 5]   # 일하는 3, 개인 4, 쓰던 답 6, 못 읽은 7 은 남음


def test_button_count_is_checked_count(mgr, monkeypatch):
    _fill(mgr, monkeypatch)
    count, seen = mgr.spare_count(), _press(mgr, monkeypatch, "")
    mgr.close_spare_windows()
    assert count == sum(close for _h, _n, close, _w in seen[0][0]) == 2


def _waiting(m, monkeypatch, n=2, auto=False):
    """창 제한 3 이 꽉 찬 채 단추로 이어서 할 계정 n 개가 줄 서 있음."""
    keys = [f"Profile {i}" for i in range(11, 11 + n)]
    monkeypatch.setattr(m, "pc_limit", lambda name, default=0: 3 if name == "max_windows" else default)
    monkeypatch.setattr(cp, "browser_has_window", lambda _n: True)
    m._start_resume_session(keys, auto=auto, force=not auto)
    m.resume_session["active"].update(keys)
    for k in keys:
        m.pending_continue[k] = time.time() + 300
        m.launch_queue.append((k, CHAT_3, True))
    return keys


def test_full_windows_make_room_while_resuming(mgr, monkeypatch):
    spawned = []
    monkeypatch.setattr(mgr, "launch_next", cp.Manager.launch_next.__get__(mgr))
    monkeypatch.setattr(cp.subprocess, "Popen", lambda args, **_k: spawned.append(args))
    monkeypatch.setattr(cp.QTimer, "singleShot", staticmethod(lambda *_a: None))
    _fill(mgr, monkeypatch)
    _waiting(mgr, monkeypatch)
    mgr.launch_next()
    assert spawned == [] and mgr.closed[0] == 5 and 1 in mgr.closed   # 일시 중지 먼저, 다음 끝난 창
    assert 2 in mgr.windows and 3 in mgr.windows and 4 in mgr.windows
    mgr.windows.pop(4)   # 자리가 나면 바로 엶
    mgr.launch_next()
    assert len(spawned) == 1


def test_no_room_opens_a_few_more_only_with_memory(mgr, monkeypatch):
    spawned = []
    monkeypatch.setattr(mgr, "launch_next", cp.Manager.launch_next.__get__(mgr))
    monkeypatch.setattr(cp.subprocess, "Popen", lambda args, **_k: spawned.append(args))
    monkeypatch.setattr(cp.QTimer, "singleShot", staticmethod(lambda *_a: None))
    for h in (1, 2, 3):
        _add_win(mgr, h, f"Profile {h}", ASKING_TEXT, time.time() - 300, status="내 답 필요")
    _waiting(mgr, monkeypatch)
    monkeypatch.setattr(cp, "memory_used_percent", lambda: 95)
    mgr.launch_next(); mgr.launch_next()
    assert spawned == [] and mgr.closed == []
    monkeypatch.setattr(cp, "memory_used_percent", lambda: 40)
    mgr.launch_next()
    assert len(spawned) == 1


def test_auto_session_never_exceeds_or_hurries(mgr, monkeypatch):
    _fill(mgr, monkeypatch)
    _waiting(mgr, monkeypatch, auto=True)
    mgr._make_room_for_resume()
    assert mgr.closed == []
    mgr._room_empty = True
    assert mgr._extra_windows(0) == 0


def test_waiting_for_room_is_not_expired(mgr, monkeypatch):
    key = _waiting(mgr, monkeypatch, n=1)[0]
    now = time.time()
    mgr.resume_tick(now + 400)
    assert key in mgr.pending_continue and mgr.launch_queue
    mgr.resume_tick(now + 1000)
    assert key not in mgr.pending_continue and not mgr.launch_queue


def test_memory_reading_is_a_percent():
    assert 0 < cp.memory_used_percent() <= 100


def test_window_being_resumed_is_never_checked(mgr, monkeypatch):
    """이어서 하는 중인 소진 창은 '토큰 끝남'으로 닫히지 않는다(ISSUE-257)."""
    _fill(mgr, monkeypatch)
    mgr.pending_continue["Profile 5"] = time.time() + 60
    assert {h: close for h, close, _why in mgr.judge_windows()}[5] is False
