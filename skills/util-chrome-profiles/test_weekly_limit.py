from datetime import datetime
import json

import pytest

import chrome_profiles as cp
import stuck_watch
import usage_pause
from test_chrome_profiles_ui import _make_manager


def _window(mgr):
    mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome",
                         "item": cp.QListWidgetItem(), "watch": False, "last_change": 0.0,
                         "alerted": False, "last_read": 0.0, "text_watch": set(), "text_seen": set()}}
    mgr.pause_box.setChecked(True)
    mgr.note_spent = lambda _hwnd: None
    mgr.notify = lambda *args, **kwargs: None


def _clock(monkeypatch, now):
    class FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return now

    monkeypatch.setattr(cp, "datetime", FakeDateTime)
    monkeypatch.setattr(usage_pause, "datetime", FakeDateTime)


def test_real_manager_records_weekly_limit_and_keeps_future_closed_account_waiting(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        _window(mgr)
        _clock(monkeypatch, datetime(2026, 12, 26, 17, 41))
        first = "주간 메시지 한도에 도달했습니다. 한도는 12월 27일 오전 10:00에 초기화되며, 또는 업그레이드하여 더 높은 한도를 이용하실 수 있습니다."
        second = "무료 메시지를 모두 사용하셔서 12월 27일 오전 10:00까지 메시지를 보내실 수 없습니다"
        for text in (first, second):
            mgr.on_texts({701: {"text": text, "pause_line": text, "url": "https://claude.ai/chat/1"}})
            saved = usage_pause.load(mgr.pause_path)[mgr.sid("Profile 1")]
            assert saved["resume"] == "2026-12-27T10:00"
            assert mgr.pause_text("Profile 1", datetime(2026, 12, 26, 17, 41)) == "⏸ 내일 10:00까지 (16시간 19분)"
    finally:
        mgr.close()


def test_later_weekly_limit_waits_until_full_date_and_is_not_auto_resume_target(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        _window(mgr)
        _clock(monkeypatch, datetime(2026, 12, 26, 17, 41))
        text = "주간 메시지 한도에 도달했습니다. 한도는 12월 30일 오전 10:00에 초기화됩니다."
        mgr.on_texts({701: {"text": text, "pause_line": text, "url": "https://claude.ai/chat/1"}})
        sid = mgr.sid("Profile 1")
        assert mgr.pause_of("Profile 1") == datetime(2026, 12, 30, 10)
        assert mgr.pause_text("Profile 1", datetime(2026, 12, 26, 17, 41)).startswith("⏸ 12/30 10:00까지")
        mgr.cfg["closed_states"][sid] = {"state": "interrupted", "resume": "2026-12-30T10:00", "at": "2026-12-26T17:41"}
        mgr.windows = {}
        _clock(monkeypatch, datetime(2026, 12, 27, 10, 1))
        assert mgr.spent_waiting("Profile 1") == datetime(2026, 12, 30, 10)
        assert mgr.spent_targets() == []
        _clock(monkeypatch, datetime(2026, 12, 30, 10, 1))
        assert mgr.spent_waiting("Profile 1") is None
        assert len(mgr.spent_targets()) == 1
    finally:
        mgr.close()


def test_dialog_fallback_is_thread_side_and_none_text_still_records(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        _window(mgr)
        _clock(monkeypatch, datetime(2026, 12, 26, 17, 41))
        line = "한도는 12월 27일 오전 10:00까지 무료 메시지를 보낼 수 없습니다"
        monkeypatch.setattr(cp, "dialog_pause_text", lambda hwnd: line)
        assert cp.find_pause_line(None, 701) == line

        # 실제 TextScanner._run 경로에서 페이지 글이 None이면 뒤쪽 읽기가 모달을 찾아 pause_line 을 만든다.
        monkeypatch.setattr(cp, "page_url", lambda _hwnd: "https://claude.ai/")
        monkeypatch.setattr(cp, "page_text", lambda _hwnd: None)
        monkeypatch.setattr(cp, "win_title", lambda _hwnd: "Claude")
        monkeypatch.setattr(cp, "recent_chats", lambda _hwnd: [])
        scanner = cp.TextScanner()
        scanner.read_replies = False
        scanner.try_allow = lambda *_args: None
        scanned = {}
        scanner.done.connect(lambda rows: scanned.update(rows))
        scanner._run([701])
        assert scanned[701]["text"] is None and scanned[701]["pause_line"] == line

        def no_ui_on_screen(*_args):
            raise AssertionError("화면 스레드에서 dialog_pause_text 를 부르면 안 됨")

        monkeypatch.setattr(cp, "dialog_pause_text", no_ui_on_screen)
        scanned[701]["url"] = "https://claude.ai/chat/1"
        mgr.on_texts(scanned)
        assert mgr.pause_of("Profile 1") == datetime(2026, 12, 27, 10)
        mgr.pauses.clear()
        mgr.on_texts({701: {"text": None, "url": "https://claude.ai/chat/1"}})  # 값이 빠져도 화면 쪽 UIA 를 다시 읽지 않음
    finally:
        mgr.close()


def test_pause_suppresses_never_started_but_real_never_started_still_notifies(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        _window(mgr)
        _clock(monkeypatch, datetime(2026, 12, 26, 17, 41))
        line = "주간 메시지 한도에 도달했습니다. 한도는 12월 27일 오전 10:00에 초기화됩니다."
        mgr.record_pause("Profile 1", line, announce=False)
        mgr.windows[701]["chat_url"] = "https://claude.ai/chat/1"
        mgr._stuck_seen = stuck_watch.SeenKinds()
        mgr._stuck_log_at = {}
        mgr._write_stuck_report = lambda *args: None
        mgr._redraw_before_stuck = lambda *args: False
        notices = []
        mgr.notify = lambda *args, **kwargs: notices.append(args)
        mgr._stuck_watches = {701: {"key": "Profile 1", "name": "계정1", "url": "https://claude.ai/chat/1",
                                    "sent_at": 1000.0, "watch": stuck_watch.Watch("계정1", 1000.0)}}
        monkeypatch.setattr(cp.time, "time", lambda: 1121.0)
        result = {701: {"read_at": 1121.0, "url": "https://claude.ai/chat/1", "text": "대기 화면",
                        "chat": None, "buttons": []}}
        mgr._process_stuck_results(result)
        assert notices == []
        assert not mgr._stuck_watches[701].get("stuck")

        mgr.pauses = {}
        mgr._process_stuck_results(result)
        assert notices and notices[0][0].startswith("🧱")
        assert mgr._stuck_watches[701]["stuck"]["kind"] == stuck_watch.KIND_NEVER_STARTED
    finally:
        mgr.close()


def test_old_wrong_resume_is_fixed_on_read_and_written_with_next_pause_write(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        _clock(monkeypatch, datetime(2026, 12, 26, 17, 41))
        mgr.pause_path.write_text(json.dumps({
            mgr.sid("Profile 1"): {"resume": "2026-12-27T10:00", "seen": "2026-12-26T17:41",
                                   "text": "한도는 12월 30일 오전 10:00까지 메시지를 보낼 수 없습니다", "kind": "pause"},
            mgr.sid("Profile 2"): {"resume": "2026-12-27T10:00", "seen": "2026-12-26T17:41",
                                   "text": "한도는 12월 25일 오전 10:00까지 메시지를 보낼 수 없습니다", "kind": "pause"},
        }, ensure_ascii=False), encoding="utf-8")
        mgr.reload_pauses(force=True)
        assert mgr.pause_of("Profile 1") == datetime(2026, 12, 30, 10)
        assert mgr.sid("Profile 2") not in mgr.pauses
        assert json.loads(mgr.pause_path.read_text(encoding="utf-8"))[mgr.sid("Profile 1")]["resume"] == "2026-12-27T10:00"
        mgr.record_pause("Profile 2", "한도는 12월 30일 오전 10:00까지 메시지를 보낼 수 없습니다", announce=False)
        saved = json.loads(mgr.pause_path.read_text(encoding="utf-8"))
        assert saved[mgr.sid("Profile 1")]["resume"] == "2026-12-30T10:00"
    finally:
        mgr.close()


def test_past_date_is_ignored_and_date_free_five_hour_text_keeps_old_behavior(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        _window(mgr)
        _clock(monkeypatch, datetime(2026, 12, 26, 17, 41))
        old = "한도는 12월 25일 오전 10:00까지 무료 메시지를 보낼 수 없습니다"
        mgr.on_texts({701: {"text": old, "pause_line": old, "url": "https://claude.ai/"}})
        assert mgr.pause_of("Profile 1") is None

        _clock(monkeypatch, datetime(2026, 12, 26, 18, 52))
        stale = "오후 5:50까지 무료 메시지를 모두 사용했습니다."
        mgr.on_texts({701: {"text": stale, "pause_line": stale, "url": "https://claude.ai/"}})
        assert mgr.pause_of("Profile 1") is None

        _clock(monkeypatch, datetime(2026, 12, 26, 16, 0))
        future = "오후 5:50까지 무료 메시지를 모두 사용했습니다."
        mgr.on_texts({701: {"text": future, "pause_line": future, "url": "https://claude.ai/"}})
        assert mgr.pause_of("Profile 1") == datetime(2026, 12, 26, 17, 50)
        assert mgr.pause_text("Profile 1", datetime(2026, 12, 26, 16, 0)).startswith("⏸ 17:50까지")
    finally:
        mgr.close()


@pytest.mark.parametrize("line", [
    "168 은 주간 메시지 한도에 도달해 12월 30일 오전 10:00에 초기화됩니다.",
    '"주간 메시지 한도에 도달했습니다. 한도는 12월 30일 오전 10:00에 초기화" 라는 안내가 떴습니다.',
    "- 무료 메시지를 모두 사용하셔서 12월 30일 오전 10:00까지 — 이 문구를 읽게 고쳤습니다.",
])
def test_worker_reply_about_a_limit_is_not_a_limit(monkeypatch, line):
    """작업자 답을 한도로 보면 그 계정이 며칠을 쉰다."""
    _clock(monkeypatch, datetime(2026, 12, 26, 17, 41))
    monkeypatch.setattr(cp, "dialog_pause_text", lambda _hwnd: None)
    assert cp.find_pause_line(f"고쳤습니다.\n{line}\n메시지를 입력하세요", 701) is None


def test_real_page_with_both_texts_is_found(monkeypatch):
    _clock(monkeypatch, datetime(2026, 12, 26, 17, 41))
    banner = "무료 메시지를 모두 사용하셔서 12월 27일 오전 10:00까지 메시지를 보내실 수 없습니다"
    assert cp.find_pause_line(f"작업 번호를 바꿀게요.\n계속\n{banner}\n업그레이드\n메시지를 입력하세요...") == banner


@pytest.mark.parametrize("url, title, read", [("", "MR !101 - Claude", True), ("https://github.com/x", "Claude - GitHub", False)])
def test_covered_window_is_known_by_title_only_when_address_is_missing(qapp, monkeypatch, url, title, read):
    _clock(monkeypatch, datetime(2026, 12, 26, 17, 41))
    asked = []
    monkeypatch.setattr(cp, "dialog_pause_text", lambda hwnd: asked.append(hwnd))
    monkeypatch.setattr(cp, "page_url", lambda _hwnd: url)
    monkeypatch.setattr(cp, "page_text", lambda _hwnd: None)
    monkeypatch.setattr(cp, "win_title", lambda _hwnd: title)
    monkeypatch.setattr(cp, "is_claude_title", lambda t: t.endswith("Claude"))
    scanner = cp.TextScanner()
    scanner.read_replies = False
    scanner.try_allow = lambda *_args: None
    scanner._run([701])
    assert bool(asked) is read


def test_stuck_row_already_shown_goes_away_when_limit_is_found(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        _window(mgr)
        _clock(monkeypatch, datetime(2026, 12, 26, 17, 41))
        url = "https://claude.ai/chat/1"
        mgr._write_stuck_report = lambda *args: None
        mgr._redraw_before_stuck = lambda *args: False
        mgr._stuck_seen, mgr._stuck_log_at = stuck_watch.SeenKinds(), {}
        mgr._stuck_watches = {701: {"key": "Profile 1", "name": "계정1", "url": url, "sent_at": 1000.0,
                                    "watch": stuck_watch.Watch("계정1", 1000.0)}}
        monkeypatch.setattr(cp.time, "time", lambda: 1121.0)
        result = {701: {"read_at": 1121.0, "url": url, "text": "대기 화면", "chat": None, "buttons": []}}
        mgr._process_stuck_results(result)
        assert mgr._stuck_watches[701].get("stuck")
        mgr.record_pause("Profile 1", "무료 메시지를 모두 사용하셔서 12월 27일 오전 10:00까지 메시지를 보내실 수 없습니다", announce=False)
        mgr._process_stuck_results(result)
        assert not mgr._stuck_watches[701].get("stuck")
    finally:
        mgr.close()
