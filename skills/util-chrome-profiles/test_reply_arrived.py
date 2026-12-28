"""ISSUE-250 '답 옴'과 '새 일 받기' 가르기 · 세로줄 맨 위 두 번 누름."""
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

import chrome_profiles as cp
import reply_memory
import side_bar
from side_bar import card_line
from test_chrome_profiles_ui import _make_manager

URL = "https://claude.ai/chat/00000000-0000-0000-0000-000000000001"
DONE = "작업 마쳤습니다.\n사용자가 결정하거나 해줄 일: 없음"


def chat(text=DONE, mine="해 줘", streaming=False):
    msgs = [{"who": "나", "text": mine}]
    if text:
        msgs.append({"who": "Claude", "text": text})
    return {"streaming": streaming, "messages": msgs}


def reply(c):
    return {"chat": c, "status": "답하는 중" if c["streaming"] else "끝남", "sleeping": False, "seen": 1.0,
            "sig": (1,), "still_since": 1.0}


@pytest.fixture
def mgr(qapp, tmp_path, monkeypatch):
    m = _make_manager(tmp_path, monkeypatch)
    m.front = False
    m.signals = []
    monkeypatch.setattr(cp, "is_foreground_window", lambda _h: m.front)
    monkeypatch.setattr(cp, "win_title", lambda _h: "그림 도장 - Claude")
    monkeypatch.setattr(cp, "confirm_signal", lambda n, text, **_k: m.signals.append((n, text)))
    monkeypatch.setattr(m, "viewing_other", lambda _h: None)
    key = next(iter(m.profile_info))
    m.windows = {7: {"key": key, "folder": key, "chat_url": URL, "aumid": "", "text_watch": []}}
    yield m
    m.windows, m.replies = {}, {}
    m.close()
    m.deleteLater()


def see(m, c):
    m.replies = {7: reply(c)}
    m.track_reply_seen()


def card(m):
    return m.dashboard_card(m.windows[7]["key"], cp.datetime.now(), [])


def test_answer_already_there_at_start_counts_as_seen(mgr):
    see(mgr, chat())
    assert not card(mgr)["arrived"] and not [n for n, _t in mgr.signals if n == 250]


def test_new_answer_shows_arrived_and_keeps_fresh_judgement(mgr):
    see(mgr, chat(text="", streaming=True))
    see(mgr, chat())
    c = card(mgr)
    row = card_line(c)
    assert c["arrived"] and c["fresh"]
    assert row["icon"] == "📩" and row["text"].endswith("답 옴") and row["task"].startswith("답 옴")
    assert [t for n, t in mgr.signals if n == 250 and t.startswith("답 옴 표시: ")]


def test_front_twice_in_a_row_marks_seen_but_once_does_not(mgr):
    see(mgr, chat("앞 답"))
    see(mgr, chat())
    mgr.front = True
    mgr.track_reply_seen()
    mgr.front = False
    mgr.track_reply_seen()
    assert card(mgr)["arrived"]
    mgr.front = True
    mgr.track_reply_seen()
    mgr.track_reply_seen()
    mgr.front = False
    mgr.track_reply_seen()
    assert not card(mgr)["arrived"] and card(mgr)["fresh"]
    see(mgr, chat("다른 " + DONE))
    assert card(mgr)["arrived"], "새 답이 오면 저절로 다시 표시"


def test_opening_answer_card_marks_seen(mgr):
    see(mgr, chat("앞 답"))
    see(mgr, chat())
    mgr._mark_reply_seen(URL)
    mgr.track_reply_seen()
    assert not card(mgr)["arrived"]


def test_first_answer_from_new_chat_page_shows_without_seeing_it_streaming(mgr):
    mgr.windows[7].update(chat_url=None, page="https://claude.ai/new")
    mgr.track_reply_seen()
    mgr.windows[7].update(chat_url=URL, page=URL)
    see(mgr, chat())
    assert card(mgr)["arrived"]


@pytest.mark.parametrize("mine,text", [
    ("다음", DONE),
    ("선생님이 물으셔서 상담이니 답만 해 줘", "이렇게 보입니다.\n[상태] 상담 답변 완료"),
])
def test_automatic_or_manager_question_is_not_marked(mgr, mine, text):
    see(mgr, chat("앞 답"))
    see(mgr, chat(text, mine=mine))
    assert not card(mgr)["arrived"]


def test_unseen_answer_survives_restart(mgr):
    see(mgr, chat("앞 답"))
    see(mgr, chat())
    mgr._save_reply_memory()
    mgr._replies_before, mgr._reply_seen = reply_memory.take_all(mgr._reply_memory_path())
    mgr.replies, mgr._reply_arrived = {}, set()
    mgr.windows[7]["chat_url"] = None
    mgr.track_reply_seen()
    assert card(mgr)["arrived"]


def test_clicking_fresh_row_with_unread_answer_only_shows_window(mgr, monkeypatch):
    went = []
    monkeypatch.setattr(cp, "activate", lambda h: went.append(h))
    monkeypatch.setattr(mgr, "open_fresh_in_existing", lambda *_a: went.append("새 대화"))
    mgr.side_bar_activate({"hwnd": 7, "key": mgr.windows[7]["key"], "fresh": True, "arrived": True})
    assert went == [7]


@pytest.fixture
def bar(mgr, monkeypatch):
    opened = []
    monkeypatch.setattr(mgr, "show_manager", lambda: opened.append(1))
    b = side_bar.SideBar(mgr)
    monkeypatch.setattr(b.settings, "setValue", lambda *_a: None)   # 설정은 안 남긴다
    monkeypatch.setattr(b, "place", lambda: None)
    b.show()
    b.opened = opened
    yield b
    b.hide()
    b.deleteLater()


@pytest.mark.parametrize("name", ["toggle", "view_btn"])
def test_double_click_on_top_button_opens_manager_and_leaves_state(mgr, bar, name):
    before = bar.collapsed, bar.view_mode
    button = getattr(bar, name)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    QTest.mouseDClick(button, Qt.MouseButton.LeftButton)
    QTest.mouseRelease(button, Qt.MouseButton.LeftButton)
    assert (bar.collapsed, bar.view_mode) == before and bar.opened == [1]
    assert (250, "세로줄 맨 위 더블클릭 → 매니저 창") in mgr.signals


def test_second_click_after_band_shrinks_undoes_fold_and_opens_manager(bar):
    before = bar.collapsed
    QTest.mouseClick(bar.toggle, Qt.MouseButton.LeftButton)
    assert bar.collapsed != before and bar._second_click.isVisible()
    QTest.mouseClick(bar._second_click, Qt.MouseButton.LeftButton)
    assert bar.collapsed == before and bar.opened == [1] and not bar._second_click.isVisible()


def test_double_click_on_count_line_opens_manager_but_not_lower(bar):
    QTest.mouseDClick(bar, Qt.MouseButton.LeftButton, pos=bar.count_label.geometry().center())
    assert bar.opened == [1]
    QTest.mouseDClick(bar, Qt.MouseButton.LeftButton, pos=QPoint(2, bar.height() - 2))
    assert bar.opened == [1]
