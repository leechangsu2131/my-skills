"""닫힌 대화의 답할 일을 저장하고 다시 세로줄에 보임 (ISSUE-260)."""
import time

import pytest

import kept_asks as ka
import side_bar
import chrome_profiles as cp
from test_auto_resume_slots import _add_win, _setup_mgr
from test_chrome_profiles_ui import _make_manager


U1 = "https://claude.ai/chat/26000000-0000-0000-0000-000000000001"
U2 = "https://claude.ai/chat/26000000-0000-0000-0000-000000000002"


def ask(url=U1, *, mine=(), key="Profile 1", snippet="설정 확인 부탁", since=10):
    return {"url": url, "hwnd": 11, "key": key, "name": "교사", "group": "개발", "title": "설정 확인",
            "snippet": snippet, "ask_text": snippet, "mine": list(mine), "since": since}


def win(url=U1, *, hwnd=11, key="Profile 1", status="내 답 필요", full="답 글", unread=False):
    return {"hwnd": hwnd, "key": key, "url": url, "status": status, "unread": unread, "full": full}


def tracker(tmp_path):
    return ka.KeptAsks(tmp_path / "kept_asks.json")


def test_three_asks_remain_and_return_closed_rows(tmp_path, qapp):
    m = tracker(tmp_path)
    rows, _ = m.update([ask(U1), ask(U2), ask("https://claude.ai/chat/3")], [], [win()], 100,
                       done=lambda _r: False, mark=lambda t: t)
    assert rows == []
    rows, names = m.update([], [], [], 101, done=lambda _r: False, mark=lambda t: t)
    assert len(rows) == 3 and len(names) == 3 and rows[0]["text"] == "설정 확인 부탁"
    assert all(r["closed_at"] == 101 for r in m.records.values())
    class M:
        def dashboard_state(self): return {"groups": [], "kept_asks": rows}
        def open_kept_ask(self, _url): pass
        def open_answer_card(self, _url): pass
        def side_bar_activate(self, _item): pass
        def open_dashboard(self): pass
        def profile_items(self): return []
    bar = side_bar.SideBar(M())
    try:
        bar._refresh_ask_rows({"groups": []})  # 되돌린 상태에는 닫힌 창 줄이 없어야 함
        assert bar.ask_layout.count() == 0
        bar._refresh_ask_rows({"groups": [], "kept_asks": rows})
        assert bar.ask_layout.count() == 3
        assert all("○" in bar.ask_layout.itemAt(i).widget().text() for i in range(3))
    finally:
        bar.close()


def test_finished_reply_with_teacher_todo_survives(tmp_path):
    m = tracker(tmp_path)
    m.update([ask(mine=["화면에서 확인"])], [], [win(status="끝남")], 100, done=lambda _r: False, mark=lambda t: t)
    rows, _ = m.update([], [], [], 101, done=lambda _r: False, mark=lambda t: t)
    assert len(rows) == 1


def test_sending_then_close_drops_record(tmp_path):
    m = tracker(tmp_path)
    m.update([ask()], [], [win(status="답하는 중")], 100, done=lambda _r: False, mark=lambda t: t)
    assert m.update([], [{"chat_url": U1, "status": "답하는 중", "kind": "run"}], [], 101,
                    done=lambda _r: False, mark=lambda t: t)[0] == []
    assert not m.records


def test_reopen_same_ask_has_one_open_row_and_answer_does_not_return(tmp_path):
    m = tracker(tmp_path)
    m.update([ask()], [], [win()], 100, done=lambda _r: False, mark=lambda t: t)
    rows, _ = m.update([ask()], [], [win()], 101, done=lambda _r: False, mark=lambda t: t)
    assert rows == [] and not m.records[U1]["closed_at"]
    m.update([], [{"chat_url": U1, "status": "답하는 중", "kind": "run"}], [], 102, done=lambda _r: False, mark=lambda t: t)
    assert not m.records
    assert m.update([], [], [], 103, done=lambda _r: False, mark=lambda t: t)[0] == []


def test_unread_reopen_is_hidden_and_kept(tmp_path):
    m = tracker(tmp_path)
    m.update([ask()], [], [win()], 100, done=lambda _r: False, mark=lambda t: t)
    rows, _ = m.update([], [], [win(unread=True, status="")], 101, done=lambda _r: False, mark=lambda t: t)
    assert rows == [] and U1 in m.records


def test_moved_same_window_drops_but_other_window_of_same_account_does_not(tmp_path):
    m = tracker(tmp_path)
    m.update([ask()], [], [win()], 100, done=lambda _r: False, mark=lambda t: t)
    assert m.update([], [], [win(U2)], 101, done=lambda _r: False, mark=lambda t: t)[0] == []
    assert U1 not in m.records
    m.update([ask()], [], [win()], 102, done=lambda _r: False, mark=lambda t: t)
    rows, _ = m.update([], [], [win(U2, hwnd=12)], 103, done=lambda _r: False, mark=lambda t: t)
    assert [r["url"] for r in rows] == [U1]


def test_restart_load_and_corrupt_file(tmp_path):
    m = tracker(tmp_path)
    m.update([ask()], [], [win()], 100, done=lambda _r: False, mark=lambda t: t)
    m.update([], [], [], 101, done=lambda _r: False, mark=lambda t: t)
    assert U1 in tracker(tmp_path).records
    (tmp_path / "kept_asks.json").write_text("{bad json", encoding="utf-8")
    assert tracker(tmp_path).records == {}


def test_done_settled_and_expired_records_are_removed(tmp_path):
    m = tracker(tmp_path)
    m.update([ask()], [], [win()], 100, done=lambda _r: False, mark=lambda t: t)
    m.update([], [], [], 101, done=lambda _r: True, mark=lambda t: t)
    assert U1 not in m.records
    m.update([ask()], [], [win()], 200, done=lambda _r: False, mark=lambda t: t)
    m.update([], [], [], 201, done=lambda _r: False, mark=lambda t: t)
    assert m.update([], [], [], 201 + ka.KEEP_SECONDS + 1, done=lambda _r: False, mark=lambda t: t)[0] == []


def test_only_ask_rows_are_saved_and_ask_rows_exposes_snippet():
    groups = [{"name": "개발", "cards": [{"kind": "ask", "open": True, "chat_url": U1, "key": "Profile 1",
               "name": "교사", "ask_short": "짧은 표시", "ask_text": "긴 물음", "mine": []}]}]
    rows, _ = side_bar.ask_rows(groups, (), {}, limit=10_000)
    assert rows[0]["snippet"] == "짧은 표시"
    assert side_bar.ask_rows([{**groups[0], "name": "미분류"}], (), {})[0] == []


def test_new_answer_mark_can_restore_after_put_away(tmp_path):
    m = tracker(tmp_path)
    m.update([ask()], [], [win()], 100, done=lambda _r: False, mark=lambda t: t)
    m.update([], [], [], 101, done=lambda _r: False, mark=lambda t: t)
    rec = m.records[U1]
    assert not m.update([], [], [], 102, done=lambda r: r["reply_full"] == "답 글", mark=lambda t: t)[0]
    m.records[U1] = rec
    m.records[U1]["reply_full"] = "새 답 글"
    rows, _ = m.update([], [], [], 103, done=lambda _r: False, mark=lambda t: t)
    assert len(rows) == 1


def test_open_kept_ask_is_throttled_and_put_away_uses_existing_todo_path(qapp, monkeypatch, tmp_path):
    monkeypatch.setattr(cp.state_log, "state_dir", lambda: tmp_path)
    mgr = _make_manager(tmp_path, monkeypatch)
    mgr.kept_asks = tracker(tmp_path)
    mgr.kept_asks.records[U1] = {**ask(), "reply_full": "짧은 답", "closed_at": 1}
    opened, put = [], []
    monkeypatch.setattr(mgr, "open_chat_url", lambda k, u: opened.append((k, u)))
    monkeypatch.setattr(mgr, "_put_away_todo", lambda item: put.append(item))
    try:
        mgr.open_kept_ask(U1)
        mgr.open_kept_ask(U1)
        assert opened == [("Profile 1", U1)]
        mgr.put_away_kept_ask(U1)
        assert len(put) == 1 and U1 not in mgr.kept_asks.records
    finally:
        mgr.close()


def test_kept_count_is_in_collapsed_label_and_unchanged_file_is_not_rewritten(qapp, tmp_path, monkeypatch):
    class M:
        def dashboard_state(self): return {"groups": [], "kept_asks": [{"url": U1, "name": "교사", "text": "설정 확인 부탁", "ask_text": "설정 확인 부탁", "since": 1}]}
        def open_kept_ask(self, url): self.opened = url
        def open_answer_card(self, url): self.opened = url
        def side_bar_activate(self, item): pass
        def open_dashboard(self): pass
        def profile_items(self): return []
    bar = side_bar.SideBar(M())
    try:
        store = tracker(tmp_path)
        writes = []
        original_write = ka.atomic_file.write_text
        monkeypatch.setattr(ka.atomic_file, "write_text", lambda path, text: (writes.append(text), original_write(path, text))[1])
        assert not store.save() and writes == []
        store.records[U1] = {**ask(), "reply_full": "답 글", "closed_at": 1}
        assert store.save() and len(writes) == 1
        assert not store.save() and len(writes) == 1
        bar.collapsed = True
        bar._refresh_ask_rows({"groups": [], "kept_asks": [{"url": U1, "name": "교사", "text": "설정 확인 부탁", "ask_text": "설정 확인 부탁", "since": 1}]})
        button = bar.ask_layout.itemAt(0).widget()
        assert button.text() == "?1" and "○" in button.toolTip()
        button.click()
        assert bar.manager.opened == U1
        bar.manager.ask_snoozed = {U1: time.time() + 60}
        bar._refresh_ask_rows({"groups": [], "kept_asks": [{"url": U1, "name": "교사", "text": "설정 확인 부탁", "ask_text": "설정 확인 부탁", "since": 1}]})
        assert bar.ask_layout.count() == 0
    finally:
        bar.close()


# ───── 진짜 매니저의 현황 계산(dashboard_state)을 거쳐 ─────
ASKING = "어느 방식으로 진행할까요? 1번과 2번 중 골라 주세요."
OTHER = "가로로 할까요, 세로로 할까요?"


@pytest.fixture
def real(qapp, tmp_path, monkeypatch):
    m = _setup_mgr(tmp_path, monkeypatch, qapp)
    m.cfg["groups"] = [{"name": "개발", "profiles": ["Profile 1", "Profile 2"]}]
    m.rebuild_tree()
    m._windows_seen = True
    m.signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda n, text, **_k: m.signals.append(text) if n == 260 else None)
    yield m
    m.close()


def put(m, hwnd, key, url, text=ASKING, status="내 답 필요", **kw):
    _add_win(m, hwnd, key, text, time.time() - 60, url=url, status=status, **kw)


def shut(m, hwnd):
    m.windows.pop(hwnd)
    m.replies.pop(hwnd, None)


def kept_urls(m):
    return [r["url"] for r in m.dashboard_state()["kept_asks"]]


def test_real_manager_keeps_ask_after_closing_and_drops_it_when_answered(real):
    m = real
    put(m, 1, "Profile 1", U1)
    put(m, 2, "Profile 2", U2)
    assert kept_urls(m) == []                          # 열린 줄이 이미 있음
    shut(m, 1), shut(m, 2)
    assert sorted(kept_urls(m)) == [U1, U2] == sorted(kept_urls(m))
    assert len(m.signals) == 1 and "reply_full" not in m.dashboard_state()["kept_asks"][0]
    put(m, 3, "Profile 1", U1)
    assert kept_urls(m) == [U2]                        # 다시 열면 열린 줄 하나만
    put(m, 3, "Profile 1", U1, status="답하는 중", streaming=True)
    m.dashboard_state()
    shut(m, 3)
    assert kept_urls(m) == [U2]                        # 답을 보내고 닫으면 안 살아남


def test_just_started_manager_does_not_take_open_windows_as_closed(real):
    m = real
    put(m, 1, "Profile 1", U1)
    m.dashboard_state()
    again = ka.KeptAsks(m.kept_asks.path)
    m.kept_asks, m._windows_seen = again, False
    row, reply = m.windows.pop(1), m.replies.pop(1)
    assert kept_urls(m) == [] and m.signals == [] and U1 in again.records
    m.sync_windows(time.time())                        # 시험의 chrome_windows() 는 빈 목록 — 꺼진 사이 닫힌 것
    assert kept_urls(m) == [U1]
    m.windows[1], m.replies[1] = row, reply
    assert kept_urls(m) == []


def test_other_site_tab_in_front_is_not_leaving_the_chat(real):
    m = real
    put(m, 1, "Profile 1", U1)
    m.dashboard_state()
    m.replies.pop(1)
    m.windows[1].update(chat_url="", page="github.com/x/y")   # 같은 창에서 다른 탭을 봄
    assert kept_urls(m) == []
    shut(m, 1)
    assert kept_urls(m) == [U1]
    put(m, 1, "Profile 1", U1)
    m.dashboard_state()
    m.replies.pop(1)
    m.windows[1].update(chat_url="", page="claude.ai/new")    # 새 채팅으로 옮김 — 지금까지처럼 뺀다
    m.dashboard_state()
    shut(m, 1)
    assert kept_urls(m) == []


def test_done_button_holds_until_a_new_answer(real):
    m = real
    put(m, 1, "Profile 1", U1)
    m.dashboard_state()
    shut(m, 1)
    m.dashboard_state()
    m.put_away_kept_ask(U1)
    assert kept_urls(m) == []
    put(m, 1, "Profile 1", U1)
    m.dashboard_state()
    shut(m, 1)
    assert kept_urls(m) == []                          # 같은 답으로 다시 열었다 닫아도
    put(m, 1, "Profile 1", U1, text=OTHER)
    m.dashboard_state()
    shut(m, 1)
    assert kept_urls(m) == [U1]


def test_putting_away_one_of_two_closed_answers_keeps_the_other_after_reload(real):
    m = real
    for url, text in ((U1, ASKING), (U2, OTHER)):
        m.kept_asks.records[url] = {
            "url": url, "key": "Profile 1", "name": "Profile 1", "group": "개발",
            "title": "작업", "text": text, "ask_text": text, "mine": [text],
            "reply_full": text, "since": 1.0, "hwnd": 0, "closed_at": 2.0,
        }
    m.kept_asks.save()
    assert sorted(m.kept_asks.records) == [U1, U2]

    m.put_away_kept_ask(U1)
    assert list(m.kept_asks.records) == [U2]
    again = ka.KeptAsks(m.kept_asks.path)
    m.kept_asks = again
    assert list(m.kept_asks.records) == [U2]
    assert m.cfg["todo_did"][m.sid("Profile 1")] == cp.reply_mark(ASKING)
    m.cfg = m.cfg_to_file()  # 다음 실행에서 읽는 공유 설정 모양
    reply = {"status": "내 답 필요", "chat": {"messages": [{"who": "Claude", "text": ASKING}]}}
    assert m._reply_put_away("Profile 1", reply) is True


@pytest.mark.parametrize("closed", [False, True])
def test_sidebar_checkmark_uses_existing_put_away_and_waits_for_new_reply(real, qapp, closed, monkeypatch):
    m = real
    put(m, 1, "Profile 1", U1)
    m.dashboard_state()
    if closed:
        shut(m, 1)
    bar = side_bar.SideBar(m)
    activations = []
    monkeypatch.setattr(cp, "activate", lambda hwnd: activations.append(hwnd))
    try:
        state = m.dashboard_state()
        bar._refresh_ask_rows(state)
        assert bar.ask_layout.count() == 1
        row_button = bar.ask_layout.itemAt(0).widget()
        row_button.did_button.click()
        assert 1 in m.windows if not closed else 1 not in m.windows
        assert activations == []  # ✓ 자체는 창을 앞에 띄우지 않음

        same = m.dashboard_state()
        card = {c["key"]: c for g in same["groups"] for c in g["cards"]}["Profile 1"]
        assert card["kind"] == "done"
        assert not [t for t in same["todo"] if t.get("key") == "Profile 1" and t.get("bundle") == "ask"]
        if not closed:
            assert m.judge_windows()[0][1:] == (True, "끝남")
        bar._refresh_ask_rows(same)
        assert bar.ask_layout.count() == 0  # 같은 답은 다음 갱신에도 빠짐

        if closed:
            put(m, 1, "Profile 1", U1)
        put(m, 1, "Profile 1", U1, text=OTHER)
        new = m.dashboard_state()
        card = {c["key"]: c for g in new["groups"] for c in g["cards"]}["Profile 1"]
        assert card["kind"] == "ask"
        assert len([t for t in new["todo"] if t.get("key") == "Profile 1" and t.get("bundle") == "ask"]) == 1
        bar._refresh_ask_rows(new)
        assert bar.ask_layout.count() == 1  # 새 답은 다른 표식이라 다시 나타남
    finally:
        bar.close()


def test_merge_request_left_in_closed_window_is_still_checked(real, monkeypatch):
    m = real
    put(m, 1, "Profile 1", U1)
    m.dashboard_state()
    shut(m, 1)
    m.dashboard_state()
    monkeypatch.setattr(cp.todo_route, "wanted_refs", lambda full, *_a: ("#301",) if full else ())
    monkeypatch.setattr(cp.todo_route, "can_ask", lambda *_a: True)
    assert m.todo_refs_due(time.time()) == [("개발", "#301")]
    monkeypatch.setattr(m, "settled_todos", lambda *_a: "물었던 #301 합쳐짐")
    assert kept_urls(m) == []


def test_excluded_account_is_not_kept(real, monkeypatch):
    m = real
    monkeypatch.setattr(m, "is_claude_excluded", lambda key: key == "Profile 1")
    put(m, 1, "Profile 1", U1)
    m.dashboard_state()
    shut(m, 1)
    assert kept_urls(m) == []


def test_closed_rows_come_after_open_ones_and_before_sending(qapp):
    class M:
        ask_snoozed = {}
        ask_since = {"o1": 50.0}   # o2 는 언제부터인지 모름 — 지금처럼 맨 뒤
        class send_queue:
            waiting_urls = staticmethod(lambda: {"w"})
        def profile_items(self): return []
    card = lambda url: {"kind": "ask", "open": True, "chat_url": url, "key": url, "name": url, "ask_text": "?", "hwnd": 1}
    bar = side_bar.SideBar(M())
    try:
        bar._refresh_ask_rows({"groups": [{"name": "개발", "cards": [card("w"), card("o2"), card("o1")]}],
                               "kept_asks": [{"url": "k", "name": "k", "text": "?", "since": 1.0}]})
        texts = [bar.ask_layout.itemAt(i).widget().text() for i in range(bar.ask_layout.count())]
        assert [t.split()[:2] for t in texts] == [["?", "o1"], ["?", "o2"], ["○", "k"], ["↑", "w"]]
    finally:
        bar.close()
