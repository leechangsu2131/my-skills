"""메모리가 모자랄 때 세로줄에 남긴 부탁 창을 닫는 경계(ISSUE-261)."""
import time

import pytest

import chrome_profiles as cp
import close_dialog
from PySide6.QtWidgets import QTreeWidgetItem
from test_auto_resume_slots import CHAT_1, CHAT_2, FINISHED_TEXT
from test_auto_resume_slots import _add_win, _setup_mgr
from test_chrome_profiles_ui import qapp  # noqa: F401


ASK = "화면에서 단추를 한 번 눌러 주세요."


@pytest.fixture
def m(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    mgr.closed = []
    monkeypatch.setattr(mgr, "front_target", lambda _k: True)
    monkeypatch.setattr(mgr, "close_now", lambda hs: (mgr.closed.extend(hs), [mgr.windows.pop(h, None) for h in hs]))
    monkeypatch.setattr(cp, "read_input_draft", lambda _h: "")
    mgr._test_monkeypatch = monkeypatch
    yield mgr
    mgr.close()


def _add_ask(mgr, hwnd=11, url=CHAT_1, *, text=ASK, since=None):
    _add_win(mgr, hwnd, "Profile 1", text, since or time.time() - 9000, url=url, status="끝남")


def _keep_via_dashboard(mgr):
    """세로줄 갱신 경로가 기록을 실제로 남기게 한다."""
    group = QTreeWidgetItem(mgr.tree, ["시험 그룹"])
    item = QTreeWidgetItem(group, ["계정1"])
    item.setData(0, cp.ROLE, "Profile 1")
    url = mgr.windows[11]["chat_url"]
    mgr._test_monkeypatch.setattr(mgr, "dashboard_card", lambda _key, _now, _todo, **_kw: {
        "key": "Profile 1", "name": "계정1", "title": "시험 부탁", "chat_url": url,
        "open": True, "kind": "ask", "ask_text": ASK, "text": ASK, "mine": [], "status": "끝남",
        "hwnd": 11, "viewing": False, "task_now": "",
    })
    mgr._test_monkeypatch.setattr(mgr, "add_group_now", lambda *_a: [])
    mgr.__dict__["_windows_seen"] = True
    state = mgr.dashboard_state()
    assert state["kept_asks"] == []
    assert any(rec.get("reply_full") for rec in mgr.kept_asks.records.values())
    return next(iter(mgr.kept_asks.records.values()))


def test_memory_toggle_kept_asks_and_reason_unchanged(m, monkeypatch):
    _add_ask(m)
    _keep_via_dashboard(m)
    m.ask_snoozed[CHAT_1] = time.time() + 1800   # 잠깐 숨긴 줄도 기록은 그대로다
    assert m.judge_windows()[0][1:] == (False, "확인해 보세요: 화면에서 단추를 한 번 눌러 주세요.")
    m.memory_guard.short = True
    assert m.judge_windows()[0][1:] == (True, "확인해 보세요: 화면에서 단추를 한 번 눌러 주세요.")
    m.memory_guard.short = False
    assert not m.judge_windows()[0][1]


def test_unkept_or_changed_reply_is_left(m):
    _add_ask(m)
    m.memory_guard.short = True
    assert not m.judge_windows()[0][1]
    _keep_via_dashboard(m)
    m.replies[11]["chat"]["messages"][-1]["text"] = "새 답: " + ASK
    assert not m.judge_windows()[0][1]


def test_window_outside_front_target_is_not_judged(m, monkeypatch):
    _add_ask(m)
    _keep_via_dashboard(m)
    m.memory_guard.short = True
    monkeypatch.setattr(m, "front_target", lambda _key: False)
    assert m.judge_windows() == []


@pytest.mark.parametrize("case", ["working", "draft", "unread", "merge", "foreground", "waiting"])
def test_protected_asks_stay(m, monkeypatch, case):
    _add_ask(m)
    _keep_via_dashboard(m)
    m.memory_guard.short = True
    if case == "working":
        m.replies[11]["status"] = "답하는 중"; m.replies[11]["chat"]["streaming"] = True
    elif case == "draft":
        monkeypatch.setattr(cp, "read_input_draft", lambda _h: "입력 중")
        assert m.judge_windows({11: "입력 중"})[0][2] == "쓰던 글 있음"
        return
    elif case == "unread":
        m.replies[11]["status"] = ""
    elif case == "merge":
        monkeypatch.setattr(m, "merge_waits", lambda: [{"sid": m.sid("Profile 1")}])
        m.__dict__["_merge_sids_at"] = -1e9
    elif case == "waiting":
        m.replies[11]["chat"]["messages"][-1]["who"] = "나"
    else:
        monkeypatch.setattr(cp, "is_foreground_window", lambda _h: True)
    assert not m.judge_windows()[0][1]


def test_close_keeps_real_dashboard_record(m, monkeypatch):
    _add_ask(m)
    _keep_via_dashboard(m)
    m.memory_guard.short = True
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda number, text, **_kw: signals.append((number, text)))
    monkeypatch.setattr(cp, "read_input_draft", lambda _h: "")
    rows = []
    monkeypatch.setattr(m, "_ask_close_choice", lambda rs, _every: (rows.extend(rs) or ("pick", [11])))
    m.close_spare_windows()
    assert m.closed == [11]
    assert any(n == 261 and "메모리가 모자라 부탁 남은 창도 닫음: 1개" in text for n, text in signals)
    assert any(n == 257 and "부탁 남음 1" in text for n, text in signals)
    assert "부탁 1개는 세로줄에 남음" in m.statusBar().currentMessage()
    m.tree.clear()
    state = m.dashboard_state()
    assert state["kept_asks"] and state["kept_asks"][0]["url"] == CHAT_1


def test_spare_count_changes_when_memory_starts(m):
    _add_ask(m)
    _keep_via_dashboard(m)
    m.memory_guard.short = False
    assert m.spare_count() == 0
    m.memory_guard.short = True
    assert m.spare_count() == 1


def test_free_slots_uses_finished_first_then_kept_ask(m, monkeypatch):
    _add_ask(m, hwnd=11, since=time.time() - 9000)
    _keep_via_dashboard(m)
    _add_win(m, 12, "Profile 2", FINISHED_TEXT, time.time() - 3000, url=CHAT_2)
    monkeypatch.setattr(m, "paused_windows", lambda *_: [])
    m.memory_guard.short = True
    m._free_slots(1, hurry=True)
    assert m.closed == [12]  # 더 최근에 끝난 보통 창부터
    m._free_slots(1, hurry=True)
    assert m.closed == [12, 11]  # 일반 창이 모자라면 세로줄 부탁 창


def test_on_free_slots_read_preserves_finished_first(m, monkeypatch):
    _add_ask(m, hwnd=11, since=time.time() - 9000)
    _keep_via_dashboard(m)
    _add_win(m, 12, "Profile 2", FINISHED_TEXT, time.time() - 3000, url=CHAT_2)
    monkeypatch.setattr(m, "paused_windows", lambda *_: [])
    m.memory_guard.short = True
    m._free_slots(2, hurry=True)
    assert m.closed == [12, 11]  # 두 번째 판정도 일반 종료 창부터


def test_free_slots_signals_kept_ask_close(m, monkeypatch):
    _add_ask(m, hwnd=11)
    _keep_via_dashboard(m)
    m.memory_guard.short = True
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda number, text, **_kw: signals.append((number, text)))
    m._free_slots(1, hurry=True)
    assert m.closed == [11]
    assert [(n, text) for n, text in signals if n == 261] == [
        (261, "메모리가 모자라 부탁 남은 창도 닫음: 1개 — 할 일은 세로줄에")]


def test_one_by_one_keeps_ask_even_when_memory_is_short(m, monkeypatch):
    _add_ask(m, hwnd=11)
    _keep_via_dashboard(m)
    m.memory_guard.short = True
    m.cfg["claude_sids"] = [m.sid("Profile 1")]
    monkeypatch.setattr(m, "is_claude_window", lambda _h: True)
    monkeypatch.setattr(cp, "win_title", lambda _h: "새 탭 - Chrome")
    assert m.one_by_one_idle_windows() == []


def test_dialog_order_copy_and_toggle(qapp):  # noqa: F811
    rows = [(1, "일반", True, "끝남"), (2, "부탁", True, "하실 일: 확인"),
            (3, "남길 부탁", False, "하실 일: 선택"), (4, "남김", False, "일하는 중")]
    box = close_dialog.CloseDialog(None, rows, 4, {1, 2})
    try:
        assert [it.data(close_dialog.HWND) for it in box._items()] == [1, 2, 3, 4]
        assert box.title.text() == "창 2개를 닫을까요? (일 안 하는 창 1 · 부탁 남은 창 1)"
        assert box.sub.text() == "메모리가 모자라 부탁 남은 창도 골랐습니다 — 할 일은 세로줄에 남고, 누르면 다시 열립니다"
        assert box.ask_btn.text() == "물음은 남기기"
        box.ask_btn.click()
        assert box.ask_btn.text() == "물음도 모두 체크" and box.picked() == [1]
        box.ask_btn.click()
        assert box.ask_btn.text() == "물음은 남기기" and box.picked() == [1, 2, 3]
        assert [("세로줄에 남음" in it.text()) for it in box._items()] == [False, True, False, False]
    finally:
        box.close()
    plain = close_dialog.CloseDialog(None, [(1, "끝", True, "끝남"), (2, "질문", False, "하실 일: 선택")], 2)
    try:
        assert plain.title.text() == "일 안 하는 창 1개를 닫을까요?"
        assert plain.sub.text() == "대화는 claude.ai 에 그대로 남습니다"
        assert plain.ask_btn.text() == "물음도 모두 체크"
        plain.ask_btn.click()   # 메모리는 넉넉한데 손으로 체크 — 메모리 탓이라고 하지 않는다
        assert plain.picked() == [1, 2] and "메모리" not in plain.sub.text()
    finally:
        plain.close()


# ───── 카드도 지어내지 않고 진짜 현황 계산으로 ─────
MINE = "고치고 커밋까지 마쳤습니다.\n\n[할 일]\n- 선생님: 화면에서 단추를 한 번 눌러 확인"
QUESTION = "어느 방식으로 진행할까요? 1번과 2번 중 골라 주세요."


@pytest.fixture
def live(m, monkeypatch):
    m.cfg["groups"] = [{"name": "개발", "profiles": ["Profile 1", "Profile 2"]}]
    m.rebuild_tree()
    m._windows_seen = True
    monkeypatch.setattr(m, "paused_windows", lambda *_: [])
    m.signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda n, text, **_k: m.signals.append((n, text)))
    return m


@pytest.mark.parametrize("text, status", [(QUESTION, "내 답 필요"), (MINE, "끝남")])
def test_real_card_ask_closes_only_when_short_and_stays_on_bar(live, text, status):
    _add_win(live, 1, "Profile 1", text, time.time() - 9000, url=CHAT_1, status=status)
    live.dashboard_state()
    assert [c for _h, c, _w in live.judge_windows()] == [False]
    live.memory_guard.short = True
    assert [c for _h, c, _w in live.judge_windows()] == [True]
    live.close_now([1])
    assert [r["url"] for r in live.dashboard_state()["kept_asks"]] == [CHAT_1]


def test_hand_checked_ask_not_on_bar_is_not_promised(live, monkeypatch):
    _add_win(live, 1, "Profile 1", QUESTION, time.time() - 9000, url=CHAT_1, status="내 답 필요")   # 아직 안 적힘
    live.memory_guard.short = True
    monkeypatch.setattr(live, "_ask_close_choice", lambda _rows, _every: ("pick", [1]))
    live.close_spare_windows()
    assert live.closed == [1] and "세로줄" not in live.statusBar().currentMessage()
    assert not [t for n, t in live.signals if n == 261]


def test_merge_waiting_window_does_not_take_the_place(live, monkeypatch):
    """입력칸을 읽는 사이 오래된 창이 합치기를 기다리게 됨 — 그 창 대신 다음 창이 닫혀야 한다."""
    _add_win(live, 1, "Profile 1", FINISHED_TEXT, time.time() - 9000, url=CHAT_1)
    _add_win(live, 2, "Profile 2", FINISHED_TEXT, time.time() - 3000, url=CHAT_2)
    monkeypatch.setattr(live, "merge_waits", lambda: [{"sid": live.sid("Profile 1")}])
    live._on_free_slots_read(None, (True, {1: "", 2: ""}, None, 0), 1, None, [], hurry=True)
    assert live.closed == [2]
