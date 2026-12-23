"""작업반장 '다음 차례' 명령 매니저 처리 시험 (ISSUE-195).

실제 창·진짜 설정·네트워크 없이 대역과 tmp_path 로만 검증한다.
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import queue
import re
from datetime import datetime

import chrome_profiles as cp
import confirm_check as cc
import line_up as lu


def _make_cmd_manager(tmp_path, monkeypatch):
    logs: list[tuple[str, list]] = []
    notes: list[tuple[int, str]] = []
    monkeypatch.setattr(cp, "data_dir", lambda _skill: tmp_path)
    monkeypatch.setattr(cp, "automation_log", lambda title, items=(): logs.append((title, list(items))))
    monkeypatch.setattr(cp, "_CONFIRM_SIGNAL_LAST", {})
    monkeypatch.setattr(cp, "repo_blocked", lambda _line: "")
    monkeypatch.setattr(cp, "short_repo", lambda _line: "")

    mgr = cp.Manager.__new__(cp.Manager)
    cp.QMainWindow.__init__(mgr)
    mgr.writer_role = True
    mgr.cfg = {
        "todo_items": {},
        "worker_names": {"sid:P1": "일꾼1"},
        "worker_roles": {},
        "chat_history": {},
        "closed_states": {},
        "returned_pauses": {},
        "returned_handled": [],
        "watches": {},
        "work_status": {},
        "memo_accounts": {"MEMO1": "메모장"},
    }
    mgr.profiles = {"P1": "167 (a@example.com)", "MEMO1": "메모장"}
    mgr.profile_info = {"P1": {"name": "167"}, "MEMO1": {"name": "메모장"}}
    mgr.windows = {}
    mgr.replies = {}
    mgr.manual_continue = {}
    mgr.repo_status = {}
    mgr.recent_chats = {}
    mgr.title_suggestions = {}
    mgr.side_bar = None
    mgr.save_calls = 0

    def _save():
        mgr.save_calls += 1

    mgr.save = _save
    mgr.dashboard_note = lambda hwnd, text, **kw: notes.append((hwnd, text))
    mgr.sid = lambda key: f"sid:{key}"
    mgr.is_memo = lambda key: key == "MEMO1"
    mgr.group_of_key = lambda key: "홈페이지" if key == "P1" else ""
    mgr.group_of = lambda key: "홈페이지" if key == "P1" else ""
    mgr.pause_of = lambda key: None
    mgr.is_hard_pause = lambda key: False
    mgr.pause_text = lambda key, now_dt=None: ""
    mgr.closed_state = lambda key: None
    mgr.spent_waiting = lambda key, now_dt=None: None
    mgr.worker_name = lambda key: "일꾼1" if key == "P1" else ""
    mgr.worker_role = lambda key: {}
    mgr.card_recent = lambda sid: None
    mgr.card_menu = lambda key: {}
    mgr.done_work_keys = lambda group: set()
    mgr.watch_note = lambda key, now_dt: ""
    mgr.summary_allowed = lambda key, group=None: False
    mgr.dashboard = type("FakeSrv", (), {"actions": queue.Queue()})()
    mgr._init_answer_flow(now=100.0)
    return mgr, logs, notes


def _cleanup(mgr):
    for attr in ("send_queue_timer", "_assign_timer", "_line_up_timer"):
        t = getattr(mgr, attr, None)
        if t is not None and t.isActive():
            t.stop()


def _run_action(mgr, req):
    mgr.dashboard.actions.put(req)
    mgr.handle_dashboard_actions()


def test_command_add_starts_timer_logs_signal_and_shows_on_card(qapp, tmp_path, monkeypatch):
    mgr, logs, notes = _make_cmd_manager(tmp_path, monkeypatch)
    try:
        assert mgr._line_up_timer.isActive() is False

        _run_action(mgr, {"action": "line_up_add", "key": "P1", "hwnd": 0, "text": "첫 다음 일"})
        rows = mgr.line_up_rows("P1")
        assert len(rows) == 1
        assert rows[0]["no"] == 1
        assert rows[0]["text"] == "첫 다음 일"
        assert mgr.save_calls == 1
        # 틀린 곳 2: 명령으로 넣은 뒤 _line_up_timer 가 돌고 있어야 한다
        assert mgr._line_up_timer.isActive() is True

        # 확인 신호 형식 확인 (confirm_check.py 195 정규식)
        pat = cc.SIGNALS[195]["ok"][0]
        signal_titles = [t for t, _ in logs if t.startswith("확인 신호 — ")]
        assert any(re.search(pat, t) for t in signal_titles), signal_titles
        assert not any("(ISSUE-195) (ISSUE-195)" in t for t in signal_titles), signal_titles

        # 틀린 곳 1: dashboard_card 반환 dict 에 차례가 보여야 한다(NameError 없이)
        card = mgr.dashboard_card("P1", datetime(2026, 12, 23, 20, 0), [], group_name="홈페이지")
        assert card["line_up"] == rows
        assert card["line_up"][0]["tid"] == rows[0]["tid"]
        assert card["line_up"][0]["no"] == 1
        assert card["line_up"][0]["short"] == "첫 다음 일"
    finally:
        _cleanup(mgr)


def test_command_rejects_unknown_memo_duplicate_and_over_limit(qapp, tmp_path, monkeypatch):
    mgr, logs, notes = _make_cmd_manager(tmp_path, monkeypatch)
    try:
        # 모르는 계정
        _run_action(mgr, {"action": "line_up_add", "key": "NOPE", "hwnd": 0, "text": "일"})
        assert mgr.cfg["todo_items"] == {}
        assert any("모르는 계정" in txt for _, txt in notes)
        assert any("거절" in " ".join(items) and "모르는 계정" in " ".join(items) for _, items in logs)

        # 메모 계정
        notes.clear()
        logs.clear()
        _run_action(mgr, {"action": "line_up_add", "key": "MEMO1", "hwnd": 0, "text": "일"})
        assert mgr.cfg["todo_items"] == {}
        assert any("메모 계정" in txt for _, txt in notes)
        assert any("거절" in " ".join(items) and "메모 계정" in " ".join(items) for _, items in logs)

        # 정상 1개 넣고 같은 일 거절
        _run_action(mgr, {"action": "line_up_add", "key": "P1", "hwnd": 0, "text": "하나"})
        notes.clear()
        logs.clear()
        _run_action(mgr, {"action": "line_up_add", "key": "P1", "hwnd": 0, "text": "하나"})
        assert len(mgr.line_up_rows("P1")) == 1
        assert any("같은 계정" in txt for _, txt in notes)
        assert any("같은 계정" in " ".join(items) for _, items in logs)

        # 2개·3개 채운 뒤 4번째 거절
        _run_action(mgr, {"action": "line_up_add", "key": "P1", "hwnd": 0, "text": "둘"})
        _run_action(mgr, {"action": "line_up_add", "key": "P1", "hwnd": 0, "text": "셋"})
        assert len(mgr.line_up_rows("P1")) == 3
        notes.clear()
        logs.clear()
        _run_action(mgr, {"action": "line_up_add", "key": "P1", "hwnd": 0, "text": "넷"})
        assert len(mgr.line_up_rows("P1")) == 3
        assert any(f"{lu.MAX_PER_ACCOUNT}개까지" in txt for _, txt in notes)
        assert any(f"{lu.MAX_PER_ACCOUNT}개까지" in " ".join(items) for _, items in logs)
    finally:
        _cleanup(mgr)


def test_command_remove_uses_existing_remove_and_stops_timer(qapp, tmp_path, monkeypatch):
    mgr, logs, notes = _make_cmd_manager(tmp_path, monkeypatch)
    try:
        _run_action(mgr, {"action": "line_up_add", "key": "P1", "hwnd": 0, "text": "뺄 일"})
        tid = mgr.line_up_rows("P1")[0]["tid"]
        assert mgr._line_up_timer.isActive() is True

        # 없는 id
        notes.clear()
        _run_action(mgr, {"action": "line_up_remove", "key": "P1", "hwnd": 0, "id": "000000000000"})
        assert len(mgr.line_up_rows("P1")) == 1
        assert any("못 뺌" in txt for _, txt in notes)

        # 실제 빼기 → '적어 둔 일'로 남고 타이머 멈춤
        notes.clear()
        _run_action(mgr, {"action": "line_up_remove", "key": "P1", "hwnd": 0, "id": tid})
        assert mgr.line_up_rows("P1") == []
        assert mgr.cfg["todo_items"][tid]["state"] == "todo"
        assert "queue_sid" not in mgr.cfg["todo_items"][tid]
        assert mgr._line_up_timer.isActive() is False
        assert any("다음 차례에서 뺌" in txt for _, txt in notes)
    finally:
        _cleanup(mgr)
