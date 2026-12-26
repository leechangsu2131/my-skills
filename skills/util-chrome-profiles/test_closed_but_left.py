"""다 쓴 창을 닫아도 남아 보임(ISSUE-211) · 다시 켜면 이어서가 0개(ISSUE-212) · '그 대화로 가기'가 화면을 21초 멈춤(ISSUE-201)."""
import json
import time

import pytest

import atomic_file
import chrome_profiles as cp
from test_auto_resume_slots import CHAT_1, CHAT_2, CHAT_3, _add_closed, _add_win
from test_chrome_profiles_ui import qapp  # noqa: F401
from test_spare_windows import _fill, _press, _waiting, _why, mgr  # noqa: F401

STOPPED = "확인했습니다. 이어서 고치겠습니다."


# ───── ISSUE-211 ─────
def test_button_count_matches_what_gets_closed(mgr, monkeypatch):  # noqa: F811
    _fill(mgr, monkeypatch)
    _add_win(mgr, 6, "Profile 6", STOPPED, time.time() - 1900, url=CHAT_3)
    assert cp.reply_finish_state(STOPPED)[0] == "midway"
    count, seen = mgr.spare_count(), _press(mgr, monkeypatch)
    mgr.close_spare_windows()
    checked = [h for h, _n, close, _w in seen[0][0] if close]
    assert count == len(checked) == 3 and sorted(mgr.closed) == [1, 5, 6]
    assert mgr.spare_count() == 0   # 닫고 나면 단추에도 안 남음
    assert "남긴 창: 질문 1 · 일하는 중 1" in mgr.statusBar().currentMessage()


def test_dialog_marks_windows_that_never_said_done(mgr, monkeypatch):  # noqa: F811
    _fill(mgr, monkeypatch)
    _add_win(mgr, 6, "Profile 6", STOPPED, time.time() - 1900, url=CHAT_3)
    _add_win(mgr, 7, "Profile 7", STOPPED, time.time() - 5, url=CHAT_3)
    seen = _press(mgr, monkeypatch, "")
    mgr.close_spare_windows()
    assert _why(seen)[6] == "멈춘 지 오래됨" and _why(seen)[7] == "방금 멈춤" and _why(seen)[1] == "끝남"
    assert mgr.closed == []


@pytest.mark.parametrize("still, hurry, closes", [(300, True, False), (700, True, True), (700, False, False), (1900, False, True)])
def test_long_stopped_window_makes_room(mgr, monkeypatch, still, hurry, closes):  # noqa: F811
    _add_win(mgr, 6, "Profile 6", STOPPED, time.time() - still, url=CHAT_3)
    monkeypatch.setattr(mgr, "paused_windows", lambda *_: [])
    mgr._free_slots(1, hurry=hurry)
    assert mgr.closed == ([6] if closes else [])


def test_working_or_asking_window_is_never_room(mgr, monkeypatch):  # noqa: F811
    old = time.time() - 9000
    _add_win(mgr, 2, "Profile 2", "어느 쪽으로 할까요?", old, url=CHAT_2, status="내 답 필요")
    _add_win(mgr, 3, "Profile 3", STOPPED, old, url=CHAT_3, status="답하는 중", streaming=True)
    monkeypatch.setattr(mgr, "paused_windows", lambda *_: [])
    mgr._free_slots(2, hurry=True)
    assert mgr.closed == []


# ───── ISSUE-258 — 부탁이 남은 창은 자리를 비울 때도 안 닫음 ─────
ASKS = "커밋까지 마쳤습니다. 화면에서 단추를 한 번 눌러 주세요."   # 표시는 끝남, 답 끝은 부탁
DONE = "모두 고치고 커밋까지 마쳤습니다."


@pytest.fixture
def room(mgr, monkeypatch):  # noqa: F811
    """(매니저, 남긴 258 신호 줄). 일시 중지 창 없음, 확인 신호는 진짜 confirm_signal 로."""
    lines = []
    cp.reset_confirm_signals()
    monkeypatch.setattr(cp, "automation_log", lambda text, *_a: lines.append(text) if "ISSUE-258" in text else None)
    monkeypatch.setattr(mgr, "paused_windows", lambda *_: [])
    yield mgr, lines
    cp.reset_confirm_signals()


@pytest.mark.parametrize("hurry", [True, False])
def test_window_asking_teacher_is_not_room(room, hurry):
    m, lines = room
    _add_win(m, 6, "Profile 6", ASKS, time.time() - 9000, url=CHAT_1)
    done = []
    m._free_slots(1, hurry=hurry, on_done=done.append)
    assert m.closed == [] and done == [[]] and len(lines) == 1


def test_finished_window_is_room_before_older_asking_one(room):
    m, lines = room
    _add_win(m, 6, "Profile 6", ASKS, time.time() - 9000, url=CHAT_1)
    _add_win(m, 7, "Profile 7", DONE, time.time() - 3000, url=CHAT_2)
    m._free_slots(1, hurry=True)
    assert m.closed == [7] and lines == []   # 원하는 만큼 비웠으면 신호 없음


def test_merge_waiting_window_is_not_room(room, monkeypatch):
    m, lines = room
    _add_win(m, 6, "Profile 6", DONE, time.time() - 9000, url=CHAT_1)
    monkeypatch.setattr(m, "merge_waits", lambda: [{"sid": "sid:Profile 6"}])
    m._free_slots(1, hurry=True)
    assert m.closed == [] and "합치기 기다림" in lines[0]


def test_request_arriving_while_reading_input_keeps_window(room, monkeypatch):
    m, lines = room
    _add_win(m, 6, "Profile 6", DONE, time.time() - 9000, url=CHAT_1)

    def read(hwnd):
        m.replies[hwnd] = {**m.replies[hwnd], "chat": {"messages": [{"who": "Claude", "text": ASKS}], "streaming": False}}
        return ""
    monkeypatch.setattr(cp, "read_input_draft", read)
    done = []
    m._free_slots(1, hurry=True, on_done=done.append)
    assert m.closed == [] and done == [[]] and len(lines) == 1


def test_all_asking_closes_nothing_and_signals_once(room):
    m, lines = room
    for i in (6, 7):
        _add_win(m, i, f"Profile {i}", ASKS, time.time() - 9000, url=CHAT_1)
    done = []
    m._free_slots(2, hurry=True, on_done=done.append)
    assert m.closed == [] and done == [[]]
    m._free_slots(2, hurry=True)   # 20초 뒤 다시 — 같은 글은 안 남김
    assert len(lines) == 1 and "Profile 6 (질문)" in lines[0] and "Profile 7 (질문)" in lines[0] and "단추" not in lines[0]


@pytest.mark.parametrize("text, paused", [(ASKS, True), (DONE + " 더 할 일이 있으면 말씀해 주세요.", False)])
def test_paused_and_polite_ending_still_close(room, monkeypatch, text, paused):
    m, lines = room
    _add_win(m, 6, "Profile 6", text, time.time() - 9000, url=CHAT_1)
    monkeypatch.setattr(m, "paused_windows", lambda *_: [6] if paused and 6 in m.windows else [])
    m._free_slots(1, hurry=True)
    assert m.closed == [6] and lines == []


def test_one_by_one_start_keeps_window_asking_teacher(room):
    m, _lines = room
    m.cfg["claude_sids"] = [m.sid("Profile 6"), m.sid("Profile 7")]
    _add_win(m, 6, "Profile 6", ASKS, time.time() - 9000, url=CHAT_1)
    _add_win(m, 7, "Profile 7", DONE, time.time() - 9000, url=CHAT_2)
    assert m.one_by_one_idle_windows() == [7]


# ───── ISSUE-212 ─────
def _closed_two(m):
    for i in (11, 12):
        _add_closed(m, m.sid(f"Profile {i}"), url=CHAT_1 if i == 11 else CHAT_2)


@pytest.mark.parametrize("restarting", [True, False])
def test_unopened_resumes_survive_restart(mgr, monkeypatch, tmp_path, restarting):  # noqa: F811
    monkeypatch.setattr(mgr, "paused_windows", lambda *_: [])
    _closed_two(mgr)
    assert mgr.resume_spent(confirm=False) == 2 and mgr.spent_count() == 0
    assert "창 자리 기다림 2개" in mgr.spent_note()
    monkeypatch.setattr(mgr, "_auto_restarting", restarting, raising=False)
    mgr._keep_unopened_resumes()
    saved = tmp_path / "state" / "resume_waiting.json"
    assert saved.is_file() is restarting
    # 새로 켠 매니저처럼 메모리의 줄을 비움
    mgr.launch_queue.clear(); mgr.pending_continue.clear(); mgr.resume_session = None
    assert mgr.spent_count() == 2   # 전에는 0
    mgr._resume_after_restart()
    assert (len(mgr.launch_queue) == 2) is restarting and not saved.exists()
    if restarting:
        assert not any(r.get("unopened") for r in mgr.cfg["closed_states"].values())
        mgr.launch_queue.clear(); mgr.pending_continue.clear(); mgr.resume_session = None
        assert mgr.spent_count() == 0 and "방금 해 봄 2개" in mgr.spent_note()   # 정말 해 본 것은 10분 쉰다


def test_opened_resume_is_not_put_back(mgr, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(mgr, "paused_windows", lambda *_: [])
    _closed_two(mgr)
    mgr.resume_spent(confirm=False)
    mgr.launch_queue.pop(0)   # 하나는 창이 열림
    monkeypatch.setattr(mgr, "_auto_restarting", True, raising=False)
    mgr._keep_unopened_resumes()
    assert len(json.loads((tmp_path / "state" / "resume_waiting.json").read_text(encoding="utf-8"))["sids"]) == 1


def test_old_waiting_file_is_ignored(mgr, tmp_path):  # noqa: F811
    _closed_two(mgr)
    saved = tmp_path / "state" / "resume_waiting.json"
    atomic_file.write_text(saved, json.dumps({"at": time.time() - 3600, "sids": [mgr.sid("Profile 11")]}))
    mgr._resume_after_restart()
    assert mgr.launch_queue == [] and not saved.exists() and mgr.spent_count() == 2


# ───── ISSUE-201 — 가기 ─────
class _HeldPool:
    """뒤 작업을 잡아 두었다가 시험이 돌린다."""
    def __init__(self):
        self.jobs = []

    def start(self, job):
        self.jobs.append(job)


@pytest.fixture
def goto(mgr, monkeypatch):  # noqa: F811
    pool, front = _HeldPool(), {"h": 77, "back": []}
    _add_win(mgr, 1, "Profile 1", "끝", time.time(), url=CHAT_1)
    monkeypatch.setattr(cp.QThreadPool, "globalInstance", staticmethod(lambda: pool))
    monkeypatch.setattr(cp, "page_url", lambda _h: "https://claude.ai/new")
    monkeypatch.setattr(cp, "get_clipboard", lambda: None)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: front["h"])
    monkeypatch.setattr(cp, "keep_foreground", lambda h: front["back"].append(h))

    def navigate(hwnd, _url, timeout=20.0, sent=None, ready=None):
        assert timeout == 0   # 화면 스레드에서 기다리지 않음
        front["h"] = hwnd
        sent.append(True)
        return False
    monkeypatch.setattr(cp, "navigate", navigate)
    return mgr, pool, front


def test_goto_waits_in_background_then_returns_focus(goto, monkeypatch):
    m, pool, front = goto
    monkeypatch.setattr(cp, "wait_chat_ready", lambda _h, _u: (True, ""))
    m.goto_chat_from_dashboard(1, CHAT_2, quiet=True)
    assert len(pool.jobs) == 1 and m._goto_job is not None and front["back"] == [] and m.busy_work()
    ran = []
    monkeypatch.setattr(cp.QTimer, "singleShot", staticmethod(lambda *_a: None))
    m.when_idle(1, lambda: ran.append(1))
    assert ran == []   # 가는 동안 다른 창 일은 끼어들지 않음
    pool.jobs[0].run()
    assert m._goto_job is None and front["back"] == [77] and "그 대화로 갔습니다" in m.dashboard_log[-1]["text"]
    m.when_idle(1, lambda: ran.append(1))
    assert ran == [1]


def test_goto_leaves_screen_alone_if_teacher_moved_and_reports_why(goto, monkeypatch):
    m, pool, front = goto
    monkeypatch.setattr(cp, "wait_chat_ready", lambda _h, _u: (False, "그 대화로 가지 못함 — 주소가 안 바뀜"))
    m.goto_chat_from_dashboard(1, CHAT_2, quiet=True)
    front["h"] = 500
    pool.jobs[0].run()
    assert front["back"] == [] and "주소가 안 바뀜" in m.dashboard_log[-1]["text"] and m._goto_job is None


def test_goto_error_does_not_block_the_next_one(goto, monkeypatch):
    m, pool, _front = goto

    def boom(_h, _u):
        raise OSError("창 닫힘")
    monkeypatch.setattr(cp, "wait_chat_ready", boom)
    m.goto_chat_from_dashboard(1, CHAT_2)
    pool.jobs[0].run()
    assert m._goto_job is None and "OSError" in m.dashboard_log[-1]["text"]
