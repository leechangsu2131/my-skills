"""ISSUE-234 다시 켜도 세로줄이 비지 않게 — 직전 답 보여 주기 · 읽은 창부터 화면에."""
import json

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import chrome_profiles as cp
import reply_memory
from side_bar import ask_rows
from test_chrome_profiles_ui import _make_manager

URL = "https://claude.ai/chat/00000000-0000-0000-0000-000000000001"
CHAT = {"streaming": False, "messages": [{"who": "나", "text": "해 줘"}, {"who": "Claude", "text": "됐습니다. 이름을 A 로 할까요?"}]}
REPLY = {"chat": CHAT, "status": "내 답 필요", "last_text": CHAT["messages"][-1]["text"], "seen": 1.0, "sleeping": False,
         "sig": (2, "x"), "still_since": 1.0}


def test_memory_is_read_once_and_only_when_fresh(tmp_path):
    path = tmp_path / "m.json"
    reply_memory.save(path, {7: {"key": "P", "reply": REPLY}}, now=1000)
    assert reply_memory.take(path, now=1060)[7]["reply"]["status"] == "내 답 필요"
    assert reply_memory.take(path, now=1060) == {} and not path.exists()
    reply_memory.save(path, {7: {"key": "P", "reply": REPLY}}, now=1000)
    assert reply_memory.take(path, now=1000 + reply_memory.SAVED_MAX_SEC + 1) == {}
    for broken in ("{", "[]", '{"at": 1, "rows": 3}'):
        path.write_text(broken, encoding="utf-8")
        assert reply_memory.take(path, now=2) == {}


@pytest.fixture
def mgr(qapp, tmp_path, monkeypatch):
    m = _make_manager(tmp_path, monkeypatch)
    key = next(iter(m.profile_info))
    titles = {7: "그림 도장 - Claude"}
    monkeypatch.setattr(cp, "win_title", lambda h: titles.get(h, ""))
    monkeypatch.setattr(m, "viewing_other", lambda _h: None)
    m.windows = {7: {"key": key, "folder": key, "chat_url": URL, "aumid": "", "text_watch": []}}
    m._titles = titles
    yield m
    m.windows, m.replies = {}, {}
    m.close()
    m.deleteLater()


def _restart(m):
    """끄기 직전에 적고, 새로 켠 것처럼 비운 뒤 다시 읽는다."""
    m._save_reply_memory()
    m.replies = {}
    m.windows[7]["chat_url"] = None
    m._replies_before = reply_memory.take(m._reply_memory_path())


def test_card_and_ask_row_come_back_right_after_restart(mgr):
    mgr.replies = {7: dict(REPLY)}
    key = mgr.windows[7]["key"]
    _restart(mgr)
    card = mgr.dashboard_card(key, cp.datetime.now(), [])
    assert card["kind"] == "ask" and card["remembered"] and card["chat_url"] == URL and "A 로 할까요?" in card["ask_text"]
    assert len(ask_rows([{"name": "홈페이지", "cards": [{**card, "open": True}]}])[0]) == 1
    assert mgr.replies == {}, "저절로 보내는 기능이 보는 곳에는 옛 답을 넣지 않는다"


def test_old_answer_is_dropped_when_window_changed_or_read_again(mgr):
    mgr.replies = {7: dict(REPLY)}
    _restart(mgr)
    mgr._titles[7] = "다른 대화 - Claude"
    assert mgr.shown_reply(7) is None
    mgr._titles[7] = "그림 도장 - Claude"
    assert mgr.shown_reply(7)["status"] == "내 답 필요"
    mgr.replies = {7: {**REPLY, "status": "끝남"}}
    assert mgr.shown_reply(7)["status"] == "끝남" and mgr._reply_before(7) is None
    mgr.replies = {}
    mgr._replies_before_until = 0
    assert mgr.shown_reply(7) is None


def test_answer_waits_until_window_is_read_again(mgr, monkeypatch):
    """다시 켜자마자 답을 써도 '물음이 바뀜'으로 버리지 않고, 새로 읽은 뒤에 보낸다."""
    mgr.replies = {7: dict(REPLY)}
    _restart(mgr)
    seen = []
    monkeypatch.setattr(mgr.send_queue, "next_ready", lambda *a, **k: seen.append(k["skip_urls"]))
    mgr.send_queue.add(URL, 7, mgr.windows[7]["key"], "163", "응", 0)
    mgr._pump_send_queue(now=100.0, idle_seconds=99)
    mgr.replies = {7: dict(REPLY)}
    mgr._pump_send_queue(now=101.0, idle_seconds=99)
    assert URL in seen[0] and URL not in seen[1]
    mgr.send_queue._items.clear()


def test_scanner_sends_what_it_has_before_the_end(monkeypatch):
    scanner = cp.TextScanner()
    parts, done = [], []
    scanner.part.connect(parts.append)
    scanner.done.connect(done.append)
    monkeypatch.setattr(cp.TextScanner, "PART_SEC", 0.0)
    monkeypatch.setattr(cp, "page_url", lambda h: "https://example.com")
    monkeypatch.setattr(cp, "page_text", lambda h: f"글{h}")
    monkeypatch.setattr(cp, "read_messages", lambda h: None)
    monkeypatch.setattr(cp, "find_claude_tab", lambda h: None)
    monkeypatch.setattr(cp, "is_foreground_window", lambda h: False)
    scanner._run([1, 2])
    assert [list(p) for p in parts] == [[1], [2]] and done == [{}] and not scanner.busy


def test_parts_save_only_once_at_the_end(mgr, monkeypatch):
    saves = []
    monkeypatch.setattr(mgr, "save", lambda: saves.append(1))

    def fake(_results):
        mgr._save_pending = bool(_results) or mgr._save_pending

    monkeypatch.setattr(mgr, "_on_texts", fake)
    mgr.on_texts({7: {}}, False)
    assert saves == []
    mgr.on_texts({}, True)      # 마지막에 바뀐 것이 없어도 앞에서 미룬 것은 저장
    assert saves == [1]
    mgr.on_texts({}, True)
    assert saves == [1]


def test_clock_at_end_is_dropped_the_same_way_as_reading_the_whole_text():
    for tail in ("", " 오후 5:30", "\n12월 24일 오후 5:30\n", " 5시간 한도의 91%를 사용했습니다. 오전 1:02", "  \n "):
        for body in ("짧은 답.", "오후 3:10 에 시작했습니다. " * 60 + "끝났습니다."):
            assert cp._drop_clock(body + tail) == cp._CLOCK_END_RE.sub("", body + tail)
