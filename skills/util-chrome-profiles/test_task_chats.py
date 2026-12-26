"""ISSUE-145: 작업 줄을 누르면 그 일을 한 대화로 — 색인·누르기·저장."""
from pathlib import Path

from PySide6.QtCore import QSettings, Qt

import chat_watch
import chrome_profiles as cp
import config_merge
import task_chats
from test_chrome_profiles_ui import _make_manager, qapp  # noqa: F401

A, B, FAR = "acct:262a167@sc.gyo6.net", "acct:262a181@sc.gyo6.net", "acct:262a163@sc.gyo6.net"


def url(n):
    return f"https://claude.ai/chat/c{n}"


def build(history=None, todos=None, items=None, groups=None, local=(A, B), texts=None):
    return task_chats.build(history or {}, todos or {}, {}, items or {},
                            groups or {A: "깃허브", B: "깃허브", FAR: "깃허브"}, lambda sid: sid in local, texts)


def test_same_number_in_different_groups_stays_apart():
    index = build({A: {url(1): {"title": "T78 llm 위키"}}, B: {url(2): {"title": "T78 옵시디언 정리"}},
                   "acct:nogroup": {url(3): {"title": "T78 그룹 모름"}}}, groups={A: "깃허브", B: "옵시디언"})
    assert [r["url"] for r in index[("깃허브", "T78")]] == [url(1)]
    assert [r["url"] for r in index[("옵시디언", "T78")]] == [url(2)]


def test_numbers_are_compared_whole_and_merge_numbers_are_dropped():
    index = build({A: {url(1): {"title": "T58 MR47 PR12"}, url(2): {"title": "T114-1 손보기"}, url(3): {"title": "U1215-2"}}})
    assert set(n for _g, n in index) == {"T58", "T114-1", "U1215-2"}


def test_manager_note_beats_title_beats_messages_and_ties_go_to_recent():
    history = {A: {url(1): {"title": "T5 옛", "seen": "2026-12-20T09:00"}, url(2): {"title": "T5 새", "seen": "2026-12-22T09:00"},
                   url(3): {"title": "맡긴 대화", "seen": "2026-12-01T09:00", "tasks": ["깃허브:T5"]},
                   url(4): {"title": "내 글", "seen": "2026-12-25T09:00"}, url(5): {"title": "답", "seen": "2026-12-26T09:00"}},
               FAR: {url(6): {"title": "다른 PC", "tasks": ["깃허브:T5"]}}}
    items = {url(4): {"keys": ["T5"], "how": "내 메시지", "group": "깃허브"},
             url(5): {"keys": ["T5"], "how": "Claude 답", "group": "깃허브"}}
    history[A][url(4)]["title"], history[A][url(5)]["title"] = "알림장 내 글", "알림장 답"
    history[A][url(1)]["title"], history[A][url(2)]["title"] = "T5 알림장 옛", "T5 알림장 새"
    rows = build(history, items=items, texts={("깃허브", "T5"): "알림장 채우기"})[("깃허브", "T5")]
    assert [r["url"] for r in rows] == [url(3), url(2), url(1), url(4), url(5), url(6)]


def test_account_in_charge_comes_first():
    rows = build({A: {url(1): {"title": "T5", "tasks": ["깃허브:T5"]}}, B: {url(2): {"title": "T5 알림장 검토"}}},
                 texts={("깃허브", "T5"): "알림장 채우기"})[("깃허브", "T5")]
    assert task_chats.pick(rows, B)["url"] == url(2)
    assert task_chats.pick(rows, "acct:other")["url"] == url(1)
    assert [r["url"] for r in task_chats.ordered(rows, B)] == [url(2), url(1)]


def test_group_written_at_the_time_stays_after_account_moves():
    index = build({A: {url(1): {"title": "T78", "tasks": ["깃허브:T78"]}}}, groups={A: "옵시디언"})
    assert list(index) == [("깃허브", "T78")]


def test_tasks_survive_title_change_reload_and_two_pc_merge():
    history = {}
    assert task_chats.add_tasks(history, A, url(1), "깃허브", ["T78"], "처음 제목")
    assert not task_chats.add_tasks(history, A, url(1), "깃허브", ["t78"])
    chat_watch.note_chats(history, A, [{"url": url(1), "title": "바뀐 제목", "status": "끝남"}])
    assert history[A][url(1)]["tasks"] == ["깃허브:T78"]
    base = {"chat_history": {A: {url(1): {"title": "x"}}}}
    ours = {"chat_history": {A: {url(1): {"title": "x", "tasks": ["깃허브:T2"]}}}}
    disk = {"chat_history": {A: {url(1): {"title": "y", "tasks": ["깃허브:T1"]}}}}
    merged = config_merge.merge_config(base, ours, disk)["chat_history"][A][url(1)]
    assert merged == {"title": "y", "tasks": ["깃허브:T1", "깃허브:T2"]}


def _profiles(browser, edge):
    return {"P167": {"name": "167 (262a167@sc.gyo6.net)", "folder": "P167", "browser": browser, "sid": A},
            "P181": {"name": "181 (262a181@sc.gyo6.net)", "folder": "P181", "browser": browser, "sid": B},
            "edge:P9": {"name": "Edge · 네이버 공문서", "folder": "P9", "browser": edge, "sid": "edge:acct:doc@naver.com"}}


def _manager(tmp_path, monkeypatch, history):
    mgr = _make_manager(tmp_path, monkeypatch, profiles=_profiles)
    signals, opened, shown = [], [], []
    monkeypatch.setattr(cp, "confirm_signal", lambda n, text, **_kw: signals.append((n, text)))
    monkeypatch.setattr(mgr, "isVisible", lambda: True)
    monkeypatch.setattr(mgr, "open_chat_url", lambda key, u, **_kw: opened.append((key, u)))
    monkeypatch.setattr(mgr, "side_bar_activate", lambda row: shown.append(row))
    mgr.chat_items, mgr.work_chats_records = {}, {}
    mgr.cfg["todo_items"] = {}
    mgr.cfg["chat_history"] = history
    mgr.foreign["groups"]["깃허브"] = [A, B, FAR]
    texts = {"T78": "llm 위키 만들기", "T79": "새 이름 붙이는 앞 대화", "T80": "일 목록", "T81": "다른 PC 일", "T82": "정할 것"}
    mgr.task_boards = {"깃허브": {"tasks": {n: {"text": t} for n, t in texts.items()}}}
    mgr.task_boards_ver += 1
    monkeypatch.setattr(mgr.tree, "topLevelItemCount", lambda: 0)   # 시험의 그룹은 위 한 줄로만
    rows = [{"id": "T78", "title": "llm 위키", "status": "진행", "worker": "claude-web-167"},
            {"id": "T79", "title": "대화 모름", "status": "진행", "worker": "claude-web-181"},
            {"id": "T80", "title": "맡은 사람 없는 일", "status": "대기"},
            {"id": "T81", "title": "다른 PC 일", "status": "대기"},
            {"id": "T82", "title": "결정할 일", "status": "선생님 확인"}]
    cards = [{"key": "P181", "sid": B, "hwnd": 0, "name": "181", "worker": "claude-web-181", "kind": "idle", "work": {}}]
    state = {"groups": [{"name": "깃허브", "cards": cards}], "todo": [], "todos": [],
             "task_history": [{"group": "깃허브", "rows": rows, "older_done": 0}]}
    monkeypatch.setattr(mgr, "recent_dashboard_state", lambda: state)
    mgr.right_tabs.setCurrentIndex(0)
    mgr._task_scroll_at = None
    mgr.refresh_task_tabs()
    return mgr, signals, opened, shown


def _row(mgr, no):
    stack = [mgr.task_tree.topLevelItem(i) for i in range(mgr.task_tree.topLevelItemCount())]
    while stack:
        item = stack.pop()
        if item.text(0).startswith(f"{no} "):
            return item
        stack += [item.child(i) for i in range(item.childCount())]
    raise AssertionError(no)


HISTORY = {A: {url(78): {"title": "T78 llm 위키", "seen": "2026-12-26T09:52"},
               url(80): {"title": "T80 일 목록", "seen": "2026-12-25T10:00"}, url(82): {"title": "T82 정할 것"}},
           FAR: {url(81): {"title": "T81 다른 곳"}}}


def test_click_opens_the_chat_and_unknown_rows_behave_as_before(qapp, tmp_path, monkeypatch):  # noqa: F811
    settings = QSettings("MySkills", "ChromeProfilesManager")
    previous = settings.value("right_tab")
    mgr, signals, opened, shown = _manager(tmp_path, monkeypatch, {k: dict(v) for k, v in HISTORY.items()})
    try:
        known = _row(mgr, "T78")
        assert known.text(0).endswith(" ↗대화")
        assert "누르면 이 대화로: 167 · &#x27;T78 llm 위키&#x27; · 12-26 09:52" in known.toolTip(0)
        mgr.on_task_tree_click(known, 0)
        assert opened == [("P167", url(78))]
        assert (145, "작업에서 대화로: T78 → 167") in signals
        assert (145, "작업마다 대화 찾음: 줄 5개 중 4개") in signals

        assert "↗대화" not in _row(mgr, "T79").text(0)
        mgr.on_task_tree_click(_row(mgr, "T79"), 0)
        assert shown == [{"key": "P181", "hwnd": 0}] and len(opened) == 1

        mgr.on_task_tree_click(_row(mgr, "T80"), 0)   # 맡은 사람 없는 줄
        mgr.on_task_tree_click(_row(mgr, "T82"), 0)   # 접는 칸 안의 줄
        assert opened[1:] == [("P167", url(80)), ("P167", url(82))]
        assert mgr._task_item_info(_row(mgr, "T78")) == ("T78", "llm 위키")

        mgr.on_task_tree_click(_row(mgr, "T81"), 0)
        assert len(opened) == 3
        assert mgr.statusBar().currentMessage() == "그 대화를 한 계정(262a163)이 이 PC 에 없습니다"
    finally:
        mgr.close()
        settings.setValue("right_tab", previous) if previous is not None else settings.remove("right_tab")


def test_renamed_chat_shows_on_next_draw_and_right_click_lists_chats(qapp, tmp_path, monkeypatch):  # noqa: F811
    history = {k: dict(v) for k, v in HISTORY.items()}
    mgr, _signals, opened, _shown = _manager(tmp_path, monkeypatch, history)
    try:
        history[B] = {url(79): {"title": "이름 없음", "seen": "2026-12-26T11:00"}}
        mgr.refresh_task_tabs()
        assert "↗대화" not in _row(mgr, "T79").text(0)
        history[B][url(79)] = {"title": "T79 새 이름", "seen": "2026-12-26T11:00"}
        history[B][url(90)] = {"title": "T79 앞 대화", "seen": "2026-12-20T11:00"}
        mgr.refresh_task_tabs()
        row = _row(mgr, "T79")
        assert row.text(0).endswith(" ↗대화")
        menus = []

        class FakeMenu(cp.QMenu):
            def exec(self_menu, *_a):
                first = self_menu.actions()[0]
                chats = first.menu().actions()
                menus.append((first.text(), [a.text() for a in chats]))
                chats[1].trigger()

        monkeypatch.setattr(cp, "QMenu", FakeMenu)
        monkeypatch.setattr(mgr.task_tree, "itemAt", lambda _pos: row)
        mgr.on_task_tree_menu(mgr.task_tree.rect().center())
        assert menus == [("이 일을 한 대화", ["181 · 'T79 새 이름' · 12-26 11:00", "181 · 'T79 앞 대화' · 12-20 11:00"])]
        assert opened == [("P181", url(90))]
    finally:
        mgr.close()


def test_open_window_and_new_assignment_are_written_once(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr = _make_manager(tmp_path, monkeypatch, profiles=_profiles)
    try:
        saves = []
        monkeypatch.setattr(mgr, "save", lambda *_a: saves.append(1))
        mgr.cfg["chat_history"] = {}
        mgr.task_boards = {"깃허브": {"tasks": {"T78": {}, "T79": {}}}}
        card = {"key": "P167", "hwnd": 7, "chat_url": url(1), "chat_title": "위키 손보기", "task_now": "T78"}
        stale = {"key": "P181", "hwnd": 8, "chat_url": url(2), "chat_title": "T12 옛 일", "task_now": "T79"}
        mgr.note_card_tasks("깃허브", [card, stale])
        mgr.note_card_tasks("깃허브", [card, stale])
        assert len(saves) == 1
        assert mgr.cfg["chat_history"][A][url(1)]["tasks"] == ["깃허브:T78"]
        assert B not in mgr.cfg["chat_history"]
        assert mgr.tag_task_chat("P167", url(3), "깃허브", "T79 A4 정리")   # 작업표에 없는 A4 는 안 적음
        assert mgr.cfg["chat_history"][A][url(3)]["tasks"] == ["깃허브:T79"]
    finally:
        mgr.close()


def test_web_history_rows_get_chat_and_drop_it_when_gone(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr, *_rest = _manager(tmp_path, monkeypatch, {k: dict(v) for k, v in HISTORY.items()})
    try:
        history = [{"group": "깃허브", "rows": [{"id": "T78"}, {"id": "T81"}]}]
        mgr.add_history_chats(history)
        assert history[0]["rows"] == [{"id": "T78", "chat_url": url(78), "chat_key": "P167"}, {"id": "T81"}]
        mgr.cfg["chat_history"] = {}
        mgr.add_history_chats(history)
        assert history[0]["rows"][0] == {"id": "T78"}
    finally:
        mgr.close()


PAGES = {("깃허브", "T120"): "하이클래스 알림장 채우기까지", ("홈페이지", "T120"): "국어사전 찾기 연습 페이지를 만든다",
         ("홈페이지", "T86"): "배포(pages)와 MR 자동 검사가 모두 즉시 실패"}


def test_moved_account_links_by_words_not_by_current_group():
    index = build({A: {url(1): {"title": "T120 국어사전 찾기 연습 페이지"}}}, texts=PAGES)
    assert list(index) == [("홈페이지", "T120")]
    assert index[("홈페이지", "T120")][0]["sure"]


def test_same_number_without_common_words_is_unsure():
    rows = build({A: {url(1): {"title": "T86 합칠 항목 정리"}}}, groups={A: "홈페이지"}, texts=PAGES)[("홈페이지", "T86")]
    assert not rows[0]["sure"]
    assert task_chats.pick(rows, A) is None
    assert task_chats.ordered(rows, A) == rows


def test_particles_match_and_common_words_do_not():
    assert task_chats.words("알림장을 T5 LLM 정리") == {"알림", "llm"}
    texts = {("깃허브", "T5"): "알림장에서 고치기 작업 확인"}
    history = {A: {url(1): {"title": "T5 알림장을 채움"}, url(2): {"title": "T5 작업 확인 정리 고치기"}}}
    rows = build(history, texts=texts)[("깃허브", "T5")]
    assert [(r["url"], r["sure"]) for r in rows] == [(url(1), True), (url(2), False)]


def test_more_common_words_win_then_current_group():
    texts = {("깃허브", "T5"): "국어사전", ("홈페이지", "T5"): "국어사전 연습 페이지", ("옵시디언", "T5"): "국어사전 연습 페이지"}
    history = {A: {url(1): {"title": "T5 국어사전 연습 페이지"}}}
    assert list(build(history, groups={A: "옵시디언"}, texts=texts)) == [("옵시디언", "T5")]
    assert list(build(history, groups={A: "홈페이지"}, texts=texts)) == [("홈페이지", "T5")]


def test_manager_note_needs_no_common_words_and_unread_board_is_unsure():
    history = {A: {url(1): {"title": "맡긴 대화", "tasks": ["깃허브:T86"]}, url(2): {"title": "T9 작업표 없음"},
                   url(3): {"title": "딴 말"}}}
    items = {url(3): {"keys": ["T7"], "how": "맡기기", "group": "깃허브", "title": "딴 말"}}
    index = build(history, items=items, texts=PAGES)
    assert index[("깃허브", "T86")][0]["sure"] and index[("깃허브", "T7")][0]["sure"]
    assert not index[("깃허브", "T9")][0]["sure"]


def test_index_is_rebuilt_only_when_board_version_changes(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr, *_rest = _manager(tmp_path, monkeypatch, {A: {url(1): {"title": "T79 알림장"}}})
    try:
        first = mgr.task_chat_index()
        assert not first[("깃허브", "T79")][0]["sure"]
        assert mgr.task_chat_index() is first
        mgr.on_task_boards({"깃허브": {"tasks": {"T79": {"text": "알림장 채우기"}}}})
        assert mgr.task_chat_index()[("깃허브", "T79")][0]["sure"]
        mgr.on_task_boards({"깃허브": {"error": "못 읽음", "tasks": {"T79": {"text": "알림장 채우기"}}}})
        assert not mgr.task_chat_index()[("깃허브", "T79")][0]["sure"]
    finally:
        mgr.close()


def test_unsure_row_has_no_mark_and_only_the_menu_offers_it(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr, signals, opened, shown = _manager(tmp_path, monkeypatch, {B: {url(79): {"title": "T79 딴 일"}}})
    try:
        row = _row(mgr, "T79")
        assert "↗대화" not in row.text(0) and "누르면 이 대화로" not in row.toolTip(0)
        assert (145, "작업마다 대화 찾음: 줄 5개 중 0개") in signals
        mgr.on_task_tree_click(row, 0)
        assert not opened and shown == [{"key": "P181", "hwnd": 0}]
        history = [{"group": "깃허브", "rows": [{"id": "T79"}]}]
        mgr.add_history_chats(history)
        assert history[0]["rows"] == [{"id": "T79"}]
        menus = []

        class FakeMenu(cp.QMenu):
            def exec(self_menu, *_a):
                menus.append(self_menu.actions()[0].text())
                self_menu.actions()[0].trigger()

        monkeypatch.setattr(cp, "QMenu", FakeMenu)
        monkeypatch.setattr(mgr.task_tree, "itemAt", lambda _pos: row)
        mgr.on_task_tree_menu(mgr.task_tree.rect().center())
        assert menus == ["이 일을 한 대화 (번호만 같음)"]
        assert opened == [("P181", url(79))]
    finally:
        mgr.close()


if __name__ == "__main__":
    import pytest
    pytest.main([str(Path(__file__))])
