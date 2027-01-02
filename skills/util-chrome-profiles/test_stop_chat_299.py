"""ISSUE-299: 끝난 줄은 누르면 늘 그 대화 · 새 대화와 '이 일 멈추기'는 세로줄 오른쪽 메뉴.

진짜 Manager·진짜 세로줄(SideBar)에서 줄을 누르고 오른쪽 메뉴를 고른다. 대역은 창·브라우저에 닿는 맨 끝뿐이다.
"""
import json
import time
from datetime import datetime

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

import chat_text
import chrome_profiles as cp
import closed_work
import config_merge
import line_up
import side_bar
from test_closed_work import (WAYS, key_of, mgr, sid_of, unlock, url_of, ways)  # noqa: F401
from test_chrome_profiles_ui import qapp  # noqa: F401

DONE = "작업 마쳤습니다.\n사용자가 결정하거나 해줄 일: 없음"
ME = "1427"


def chat(text=DONE, streaming=False):
    return {"messages": [{"who": "나", "text": "해 줘"}, {"who": "Claude", "text": text, "full": text}], "streaming": streaming}


class Signal:
    def connect(self, callback):
        self.callback = callback


class Job:
    def __init__(self, work):
        self.work, self.signals = work, type("Signals", (), {"finished": Signal()})()


class Pool:
    @staticmethod
    def globalInstance():
        return Pool()

    @staticmethod
    def start(job):
        job.signals.finished.callback((True, job.work(), None, 0))


@pytest.fixture
def desk(mgr, monkeypatch):
    """창·브라우저 끝만 대역 — 무엇을 했는지 desk 에 적는다."""
    seen = {"activated": [], "navigated": [], "stopped": [], "told": [], "log": []}
    monkeypatch.setattr(cp, "activate", lambda hwnd: seen["activated"].append(hwnd) or True)
    monkeypatch.setattr(cp, "navigate", lambda hwnd, url, timeout=0, sent=None, **kw:
                        seen["navigated"].append((hwnd, url)) or (sent.append(True) if sent is not None else None))
    monkeypatch.setattr(cp, "BackgroundCall", Job)
    monkeypatch.setattr(cp, "QThreadPool", Pool)
    monkeypatch.setattr(cp.quiet_view, "read", lambda _hwnd, reader, _done, **kw: reader())
    monkeypatch.setattr(cp, "press_stop", lambda hwnd: seen["stopped"].append(hwnd) or True, raising=False)
    monkeypatch.setattr(cp, "get_clipboard", lambda: None)
    monkeypatch.setattr(cp, "keep_foreground", lambda _hwnd: None)
    monkeypatch.setattr(cp, "read_input_draft", lambda _hwnd: "")
    monkeypatch.setattr(cp, "win_title", lambda _hwnd: "끝난 일 - Claude")
    monkeypatch.setattr(cp, "is_foreground_window", lambda _hwnd: False)
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: seen["log"].append(title + " " + " ".join(lines)))
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 42)
    monkeypatch.setattr(mgr, "launch_next", lambda: None)
    monkeypatch.setattr(mgr, "default_project_of", lambda _key: (None, ""))
    monkeypatch.setattr(mgr.popup, "show_text", lambda text, _sec: seen["told"].append(text))
    monkeypatch.setattr(mgr, "is_claude_window", lambda _hwnd: True)
    monkeypatch.setattr(mgr, "remember_claude", lambda *a, **k: None)
    monkeypatch.setattr(mgr, "maybe_auto_task_title", lambda *a, **k: None)
    monkeypatch.setattr(mgr, "recent_dashboard_state", lambda: {
        "groups": [{"name": "투자", "cards": [mgr.dashboard_card(key_of(ME), datetime.now(), [])]}], "todo": []}, raising=False)
    mgr.cfg["closed_states"] = {}
    return seen


def open_window(mgr, monkeypatch, c=None, url=None):
    url = url or url_of(ME)
    mgr.windows = {42: {"key": key_of(ME), "chat_url": url, "folder": key_of(ME)}}
    mgr.replies = {}
    monkeypatch.setattr(cp, "page_url", lambda _hwnd: url)
    monkeypatch.setattr(cp, "read_messages", lambda _hwnd: c or chat())
    mgr.update_reply(42, c or chat())


def closed_done(mgr, monkeypatch):
    """끝난 채 닫힌 계정."""
    open_window(mgr, monkeypatch)
    mgr.cfg["closed_states"] = {sid_of(ME): mgr.window_close_record(42, fresh=False)}
    mgr.windows, mgr.replies = {}, {}


def card(mgr):
    return mgr.dashboard_card(key_of(ME), datetime.now(), [])


def row_of(mgr):
    bar = side_bar.SideBar(mgr)
    bar.view_mode, bar.collapsed = "all", False
    bar.refresh()
    rows = [r for r in bar.findChildren(side_bar.CardRow) if r.card_key == key_of(ME)]
    assert len(rows) == 1
    return bar, rows[0]


def click(mgr):
    bar, row = row_of(mgr)
    try:
        QTest.mouseClick(row, Qt.MouseButton.LeftButton)
    finally:
        bar.close()


def menu(mgr, monkeypatch, choose=""):
    """줄을 오른쪽 클릭해 뜬 항목 이름들. choose 를 주면 그 항목을 누른다."""
    names = []

    class Menu(side_bar.QMenu):
        def exec(self, *_a):
            names.extend(a.text() for a in self.actions() if a.text())
            if choose:
                [a for a in self.actions() if a.text() == choose][0].trigger()

    monkeypatch.setattr(side_bar, "QMenu", Menu)
    bar, row = row_of(mgr)
    try:
        assert row.contextMenuPolicy() == Qt.ContextMenuPolicy.CustomContextMenu
        row.customContextMenuRequested.emit(QPoint(1, 1))
    finally:
        bar.close()
    return names


def launched(mgr):
    return [(k, u) for k, u, _new in mgr.launch_queue]


# ───── 누르면 늘 그 대화 ─────
def test_click_finished_row_of_open_window_keeps_the_chat(mgr, desk, monkeypatch):
    open_window(mgr, monkeypatch)
    assert card(mgr)["fresh"]
    click(mgr)
    assert desk["activated"] == [42] and desk["navigated"] == [] and mgr.launch_queue == []
    assert any(t.startswith("끝난 대화 그대로 엶: 1427") for _i, t in mgr.signals_seen)


def test_click_finished_row_of_closed_account_opens_that_chat(mgr, desk, monkeypatch):
    closed_done(mgr, monkeypatch)
    assert card(mgr)["fresh"]
    click(mgr)
    assert launched(mgr) == [(key_of(ME), url_of(ME))]
    assert mgr.closed_state(key_of(ME))                          # 보기만 했으니 기록은 그대로
    assert any(t.startswith("끝난 대화 그대로 엶: 1427") for _i, t in mgr.signals_seen)


# ───── 새 일은 오른쪽 메뉴에서 ─────
def test_menu_top_opens_new_chat_in_open_window(mgr, desk, monkeypatch):
    open_window(mgr, monkeypatch)
    names = menu(mgr, monkeypatch, "새 대화로 열기")
    assert names[0] == "새 대화로 열기" and "지난 대화 열기" not in names
    assert desk["navigated"] == [(42, cp.NEW_CHAT_URL)]


def test_menu_new_chat_for_closed_account(mgr, desk, monkeypatch):
    closed_done(mgr, monkeypatch)
    menu(mgr, monkeypatch, "새 대화로 열기")
    assert mgr.sent == [key_of(ME)]                              # 196 의 새 대화 길


def test_menu_new_chat_works_for_a_stopped_chat_but_not_while_answering(mgr, desk, monkeypatch):
    open_window(mgr, monkeypatch, chat("고치는 중이었습니다.", streaming=True))
    menu(mgr, monkeypatch, "새 대화로 열기")
    assert desk["navigated"] == [] and "답하는 중" in desk["told"][-1]
    open_window(mgr, monkeypatch, chat("여기까지 하고 멈췄습니다."))
    menu(mgr, monkeypatch, "새 대화로 열기")
    assert desk["navigated"] == [(42, cp.NEW_CHAT_URL)]


# ───── 이 일 멈추기 ─────
def test_stop_presses_stop_marks_row_and_resume_brings_back(mgr, desk, monkeypatch):
    open_window(mgr, monkeypatch, chat("고치는 중입니다.", streaming=True))
    assert "이 일 멈추기" in menu(mgr, monkeypatch, "이 일 멈추기")
    assert desk["stopped"] == [42]
    line = side_bar.card_line(card(mgr))
    assert line["icon"] == "⏹" and "멈춤" in line["tooltip"] and not card(mgr)["fresh"]
    assert any(t.startswith("일 멈춤: 1427") for _i, t in mgr.signals_seen)
    assert any(t.startswith("일 멈춤") for t in desk["log"])
    names = menu(mgr, monkeypatch, "다시 하기")
    assert "이 일 멈추기" not in names
    assert side_bar.card_line(card(mgr))["icon"] != "⏹"


def test_stop_does_not_press_when_window_shows_another_chat(mgr, desk, monkeypatch):
    open_window(mgr, monkeypatch, chat(streaming=True))
    monkeypatch.setattr(cp, "page_url", lambda _hwnd: url_of("169"))
    mgr.halt_chat(key_of(ME), 42)
    assert desk["stopped"] == [] and desk["told"] and card(mgr)["halted"]


@pytest.mark.parametrize("way", WAYS)
def test_stopped_work_is_skipped_by_every_resume_way(mgr, desk, monkeypatch, ways, way):
    unlock(mgr, ME, "169")
    menu(mgr, monkeypatch, "이 일 멈추기")
    before = dict(mgr.cfg["closed_states"][sid_of(ME)])
    assert mgr.spent_count() == 1
    ways[way](mgr)
    assert mgr.sent == [key_of("169")]
    assert mgr.cfg["closed_states"][sid_of(ME)] == before        # 손뗌과 달리 기록을 안 닫는다 — 다시 하면 이어 간다
    menu(mgr, monkeypatch, "다시 하기")
    assert key_of(ME) in [k for k, _u, _r in mgr.spent_targets()]


def test_stopped_open_window_is_skipped(mgr, desk, monkeypatch):
    open_window(mgr, monkeypatch, chat("고치는 중"))
    unlock(mgr, ME)
    mgr.halt_chat(key_of(ME), 42)
    assert mgr.spent_open_targets() == []
    mgr.run_group_mode("continue", [42], quiet=True)
    assert desk["navigated"] == []
    record = dict(mgr.cfg["closed_states"][sid_of(ME)])
    mgr._run_resume_typing({"key": key_of(ME), "hwnd": 42, "label": ME, "before_count": 2})   # 이미 줄 선 이어서
    assert mgr.cfg["closed_states"][sid_of(ME)] == record        # 글을 안 치고 기록도 안 닫음
    clicked = []
    monkeypatch.setattr(cp, "auto_click_once", lambda hwnd, names, **kw: clicked.append(hwnd))
    mgr.continue_interrupted(42, send=False)
    assert clicked == []
    assert mgr.stopped_windows() == {42}                         # 백그라운드 '계속' 자동 누름도 뺌


def test_stopped_chat_gets_no_next_turn(mgr, desk, monkeypatch):
    """다음 차례(186)."""
    open_window(mgr, monkeypatch)
    mgr.cfg["todo_items"] = {}
    item = mgr._add_to_line_up(key_of(ME), "다음에는 표를 만들어 줘", "투자")
    assert item
    sent = []
    monkeypatch.setattr(mgr, "reply_from_dashboard", lambda *a, **kw: sent.append(a) or True)
    monkeypatch.setattr(mgr, "hands_busy", lambda: False)

    def pump(now):
        mgr.replies[42]["seen"] = now
        mgr._pump_line_up(now=now, idle_seconds=999)

    mgr.halt_chat(key_of(ME), 42)
    for t in range(0, 120, 10):
        pump(time.time() + t)
    assert sent == []
    mgr.unhalt_chat(key_of(ME), 42)
    for t in range(200, 320, 10):
        pump(time.time() + t)
    assert len(sent) == 1


def test_new_chat_of_the_same_account_is_not_stopped(mgr, desk, monkeypatch):
    open_window(mgr, monkeypatch)
    mgr.halt_chat(key_of(ME), 42)
    open_window(mgr, monkeypatch, url=url_of("172"))
    assert not card(mgr)["halted"] and mgr.stopped_windows() == set()


def test_stop_survives_restart_and_other_pc(mgr, desk, monkeypatch):
    unlock(mgr, ME)
    mgr.halt_chat(key_of(ME), 0)
    saved = json.loads(cp.CONFIG.read_text(encoding="utf-8"))
    assert closed_work.is_stopped(saved["work_closed"], sid_of(ME), url_of(ME))
    mine = {**saved, "work_closed": {}}                          # 다른 PC 의 옛 메모리
    merged = config_merge.merge_config(mine, mine, saved)
    assert closed_work.is_stopped(merged["work_closed"], sid_of(ME), url_of(ME))
    mgr.unhalt_chat(key_of(ME), 0)
    after = json.loads(cp.CONFIG.read_text(encoding="utf-8"))
    merged = config_merge.merge_config(saved, saved, after)      # '다시 하기'가 옛 '멈춤'에 되살아나지 않음
    assert not closed_work.is_stopped(merged["work_closed"], sid_of(ME), url_of(ME))


# ───── 검토에서 찾은 틈 (PR #391) ─────
@pytest.mark.parametrize("by", ["창", "주소", "안 멈춤"])
def test_scanner_presses_nothing_in_a_stopped_chat(mgr, desk, monkeypatch, by):
    """권한 '허용'·'계속' 자동 누름. '주소' = 방금 연 창이라 매니저가 아직 대화 주소를 모를 때."""
    pressed = []
    scanner = mgr.scanner
    monkeypatch.setattr(cp, "page_url", lambda _hwnd: url_of(ME))
    for name in ("page_text", "read_messages", "find_claude_tab", "current_project", "find_pause_line"):
        monkeypatch.setattr(cp, name, lambda *a, **k: None)
    monkeypatch.setattr(cp, "recent_chats", lambda _hwnd: [])
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 999)
    monkeypatch.setattr(cp, "auto_click_once", lambda hwnd, names, **kw: pressed.append("계속"))
    monkeypatch.setattr(scanner, "try_allow", lambda hwnd, text: pressed.append("허용"))
    open_window(mgr, monkeypatch)
    if by != "안 멈춤":
        mgr.halt_chat(key_of(ME), 42)
    if by == "주소":
        scanner.no_click = set()
    scanner.auto_click, scanner.read_replies, scanner.peek_bg_claude = ["계속"], False, False
    scanner._run([42])
    assert pressed == (["계속", "허용"] if by == "안 멈춤" else [])


@pytest.mark.parametrize("stopped", [True, False])
def test_continue_from_project_page_does_not_write_into_a_stopped_top_chat(mgr, desk, monkeypatch, stopped):
    sent, here = [], {"url": "https://claude.ai/project/p"}
    open_window(mgr, monkeypatch)
    if stopped:
        mgr.halt_chat(key_of(ME), 42)
    unlock(mgr, ME)
    before = dict(mgr.cfg["closed_states"][sid_of(ME)])
    mgr.windows[42]["chat_url"] = ""
    mgr.replies = {}                                             # 끝난 답이 읽혀 있으면 그 앞에서 멈춘다(188)
    monkeypatch.setattr(cp, "page_url", lambda _hwnd: here["url"])
    monkeypatch.setattr(mgr, "reach_project", lambda *a, **k: (here["url"], ""))
    monkeypatch.setattr(cp, "pick_project_chat", lambda *a, **k: (url_of(ME), "끝난 일"))
    monkeypatch.setattr(cp, "navigate", lambda hwnd, url, *a, **k: here.update(url=url) or True)
    for name in ("dismiss_popups", "auto_click_once"):
        monkeypatch.setattr(cp, name, lambda *a, **k: None)
    monkeypatch.setattr(cp, "is_streaming", lambda _hwnd: False)
    monkeypatch.setattr(cp, "find_input", lambda _hwnd: (object(), None))
    monkeypatch.setattr(cp, "send_text", lambda hwnd, control, text: sent.append(text) or True)
    monkeypatch.setattr(cp.off_ui, "run", lambda work: work())
    monkeypatch.setattr(cp.time, "sleep", lambda _s: None)
    for name in ("_watch_resume_reply", "_check_resume_reply_watch"):   # 답 시작 지켜보기는 이 시험 밖
        monkeypatch.setattr(mgr, name, lambda *a, **k: None)
    mgr._run_resume_typing({"key": key_of(ME), "hwnd": 42, "label": ME, "before_count": 2})
    assert bool(sent) is not stopped
    if stopped:
        assert mgr.cfg["closed_states"][sid_of(ME)] == before
