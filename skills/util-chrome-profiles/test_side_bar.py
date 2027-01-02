import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import ctypes
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
import side_bar
from side_bar import (
    AppBar, card_line, visible_todos, appbar_width, SideBar,
    group_summary, step_group, AltHold, hotkey_sheet_lines, GroupHeader, CardRow,
)


def test_card_line_kinds_and_priority():
    assert card_line({"kind": "ask", "name": "소연", "chat_title": "일"})["icon"] == "❓"
    assert card_line({"kind": "ask"})["color"] == "#e6a23c"
    assert card_line({"kind": "run", "commands": [{"cmd": "x"}], "name": "소연"})["icon"] == "⌨"
    assert card_line({"kind": "run", "commands": [{"cmd": "x"}]})["color"] == "#b48ead"
    assert card_line({"kind": "stopped", "pause": "09:20 풀림"})["color"] == "#89939e"
    assert card_line({"kind": "run", "work": {"next": "PR 검토"}})["icon"] == "🔍"
    assert card_line({"kind": "run", "work": {"next": "PR 검토"}})["color"] == "#d08770"
    assert card_line({"kind": "run"})["icon"] == "✍"
    assert card_line({"kind": "run"})["color"] == "#5e9de6"
    assert card_line({"kind": "done"})["icon"] == "✅"
    assert card_line({"kind": "done"})["color"] == "#63b883"
    assert card_line({"kind": "idle"})["icon"] == "💤"
    assert card_line({"kind": "idle"})["color"] == "#76808b"
    line = card_line({"kind": "ask", "worker": "소연", "chat_title": "3D 공작소 고치기"})
    assert line["text"].startswith("❓ 소연 · 3D") and "답변 필요" in line["tooltip"]   # 아이콘이 앞(좁은 띠에서 안 잘림)


def test_width_and_todo_limit():
    assert appbar_width(False) == 240
    assert appbar_width(True) == 52
    rows, more = visible_todos({"todo": [{"text": str(i)} for i in range(9)]})
    assert len(rows) == 6 and more == 3


def test_memory_wait_button_shows_remaining_work_and_close_action():
    text, tip = side_bar.memory_button_text(5, 91, "일 안 하는 창 4개 닫기")
    assert text == "▶ 메모리 자리 기다림 · 남은 5개 — 🧹 일 안 하는 창 닫기" and tip == text
    assert side_bar.memory_button_text(2, 91, "일 안 하는 창 4개 닫기", collapsed=True)[0] == "▶2"


def test_card_line_shows_the_task_held_on_the_board():
    closed = {"name": "165", "kind": "stopped", "kind_note": "22:30 풀림", "closed": {"state": "interrupted", "title": "홈페이지 남은 작업"},
              "task_now": "T159"}
    assert side_bar.card_line(closed)["task"] == "T159 · 홈페이지 남은 작업"
    named = {**closed, "task_now_label": "T159 받은노트 정리"}
    assert side_bar.card_line(named)["task"] == "T159 받은노트 정리 · 홈페이지 남은 작업"
    assert side_bar.card_line({"name": "165", "kind": "run", "chat_title": "T159",
                               "task_now": "T159", "task_now_label": "T159 받은노트 정리"})["task"] == "T159 받은노트 정리"
    assert side_bar.card_line({"name": "165", "kind": "run", "chat_title": "T159 틀림 기록", "task_now": "T159"})["task"] == "T159 틀림 기록"
    assert side_bar.card_line({"name": "165", "kind": "run", "chat_title": "T1599", "task_now": "T159"})["task"] == "T159 · T1599"
    assert side_bar.card_line({"name": "189", "kind": "idle", "chat_title": "홈페이지 다음 할 일"})["task"] == "홈페이지 다음 할 일"


def test_chain_rows_and_todo_deduplication():
    row = {"id": "c1", "after": "Profile 7", "after_name": "167", "to": "163", "text": "163 검토해 줘", "at": 1766489400.0, "ready": False}
    state = {"chains": [row],
             "todo_items": {"c1": {"id": "c1", "state": "todo", "after": {"name": "167"}, "text": "검토해 줘"}}}
    rows = side_bar.chain_rows(state)
    assert rows[0]["text"] == "⏳167→163 검토해 줘" and "건 시각" in rows[0]["tooltip"]
    assert side_bar.chain_rows({"chains": [{**row, "to": "", "text": "검토해 줘"}]})[0]["text"] == "⏳167→쉬는 계정 검토해 줘"
    assert side_bar.chain_rows({"chains": [{**row, "ready": True}]})[0]["text"].startswith("⏳쉬는 계정 기다림")
    assert side_bar.assign_todo_rows(state) == []


def test_appbar_new_setpos_remove_order_and_close():
    calls = []
    # API mock records message order; the class owns APPBARDATA construction.
    bar = AppBar(123, api=lambda msg, ptr: calls.append(msg) or 1)
    bar.register(240, 900)
    bar.remove()
    assert calls == [0, 2, 3, 1]
    calls.clear()
    bar.register(52, 800)
    bar.remove()
    assert calls == [0, 2, 3, 1]


def test_sidebar_close_removes_appbar(qapp):
    app = qapp
    class M:
        ROLE = 32
        def dashboard_state(self): return {"groups": [], "todos": []}
        def side_bar_activate(self, item): pass
        def open_dashboard(self): pass
        def profile_items(self): return []
    bar = SideBar(M())
    calls = []
    bar.appbar.api = lambda msg, ptr: calls.append(msg) or 1
    bar.show(); app.processEvents(); bar.close(); app.processEvents()
    assert calls[-1] == 1
    bar.deleteLater(); app.processEvents()


def test_edge_name_and_closed_title_and_pause_hour():
    """ISSUE-132: 엣지는 E(이름), 닫힌 계정도 작업 대화 제목, 멈춘 것은 시각만 작게 + 멈춘 대화 제목."""
    from side_bar import short_name, resume_hour
    assert short_name("Edge · 한멜") == "E(한멜)"
    assert short_name("Edge · 애플 학생") == "E(애플)"
    assert short_name("Edge (lee@x.kr)") == "E(lee)" and short_name("Edge") == "Edge"
    assert short_name("168 (a@b)") == "168"
    assert resume_hour("⏸ 11:10까지 (2시간 3분)") == "11시" and resume_hour("11:40 풀림") == "11시반"
    assert resume_hour("⏸ 내일 10:00까지 (16시간)") == "내일 10시" and resume_hour("12/30 10:00 풀림 · 작업 중 멈춤") == "12/30"   # 주간 한도(ISSUE-262)
    idle = card_line({"kind": "idle", "name": "173", "recent": {"title": "T141 체육 계획"}})
    assert idle["task"] == "T141 체육 계획"
    stopped = card_line({"kind": "stopped", "name": "163", "pause": "⏸ 11:10까지 (2시간)",
                         "closed": {"title": "MR80 검토"}})
    assert (stopped["task"], stopped["hour"]) == ("MR80 검토", "11시") and "11:10" in stopped["tooltip"]
    assert card_line({"kind": "stopped", "pause": "⏸ 09:20까지"})["task"] == "⏸ 09:20까지"   # 제목 모르면 예전처럼
    # ISSUE-166: 소진은 제목에 MR·검토가 있어도 ⏸, '⚠ 90% 사용' 경고는 소진 아님
    assert card_line({"kind": "stopped", "pause": "⏸ 09:10까지", "chat_title": "MR47 검토 업종비중"})["icon"] == "⏸"
    assert card_line({"kind": "ask", "pause": "⏸ 09:20까지"})["icon"] == "⏸"
    warn = card_line({"kind": "idle", "pause": "⚠ 90% 사용 · 09:50 초기화", "chat_title": "T12"})
    assert warn["icon"] == "💤" and warn["hour"] == "" and "90%" in warn["tooltip"]
    assert card_line({"kind": "done", "closed": {"state": "spent"}})["icon"] == "⏸"
    # ISSUE-165: 'claude-web-171' 은 6자로 자르면 'claude' 만 남았다 → 번호
    assert short_name("claude-web-171") == "171" and short_name("claude-web-은정") == "은정"
    assert short_name("claude") == "claude" and short_name("codex 2") == "2"


def test_sidebar_follows_manager_screen(qapp):
    class M:
        def __init__(self, screen): self._screen = screen
        def screen(self): return self._screen
        def dashboard_state(self): return {"groups": [], "todos": []}
        def side_bar_activate(self, item): pass
        def open_dashboard(self): pass
    screen = qapp.primaryScreen()
    bar = SideBar(M(screen))
    assert bar.target_screen() is screen
    bar.manager._screen = None
    assert bar.target_screen() is bar.screen()


def test_role_tag_icon_and_tooltip():
    """ISSUE-118: 띠 줄에는 꼬리표 아이콘만(여러 글자 이모지도 통째로), 풍선 도움말에 역할·전문."""
    line = card_line({"kind": "idle", "name": "165", "role": {"role": "만들기", "tag": "🧊3D", "topics": ["3D 공작소"]}})
    assert line["tag"] == "🧊" and "전문: 3D 공작소" in line["tooltip"]
    assert card_line({"kind": "idle", "role": {"tag": "🧑‍🏫수업"}})["tag"] == "🧑‍🏫"
    assert card_line({"kind": "idle"})["tag"] == ""


def _isolated_settings(monkeypatch, tmp_path):
    ini = str(tmp_path / "sidebar.ini")
    monkeypatch.setattr(side_bar, "QSettings", lambda *_: QSettings(ini, QSettings.Format.IniFormat))


def test_group_summary_counts_and_order():
    cards = [
        {"kind": "idle", "name": "a"},
        {"kind": "run", "name": "b"},
        {"kind": "idle", "name": "c"},
        {"kind": "run", "work": {"next": "PR 검토"}, "name": "d"},
        {"kind": "ask", "name": "e"},
    ]
    assert group_summary(cards) == "5  ❓1 🔍1 ✍1 💤2"
    assert group_summary([]) == "0"


def test_step_group_navigation():
    names = ["홈페이지", "투자", "미분류"]
    assert step_group(names, "홈페이지", 1) == "투자"
    assert step_group(names, "미분류", 1) == "홈페이지"
    assert step_group(names, "홈페이지", -1) == "미분류"
    assert step_group(names, "없는그룹", 1) == "홈페이지"
    assert step_group(names, None, 1) == "홈페이지"
    assert step_group([], "홈페이지", 1) is None


def test_alt_hold_delay_and_taint():
    hold = AltHold(0.7)
    assert hold.update(True, False, 1.0) is False
    assert hold.update(True, False, 1.5) is False
    assert hold.update(False, False, 1.6) is False   # 0.5초에 뗌

    assert hold.update(True, False, 2.0) is False
    assert hold.update(True, False, 2.7) is True    # Alt 만 0.7초
    assert hold.update(True, True, 2.8) is False    # 다른 키 함께 누름
    assert hold.update(True, False, 3.8) is False   # 그 번 내내 False
    assert hold.update(False, False, 3.9) is False  # 뗌

    assert hold.update(True, False, 4.0) is False   # 뗐다 다시 누르면 다시 판단
    assert hold.update(True, False, 4.7) is True


def test_hotkey_sheet_lines():
    hotkeys = {
        "show": "Ctrl+Alt+T",
        "toggle": "",
        "sidebar": "Ctrl+Alt+B",
        "sidebar_view": "Ctrl+Alt+V",
        "sidebar_next": "Ctrl+Alt+PageDown",
        "sidebar_prev": "Ctrl+Alt+PageUp",
        "code_run": "Ctrl+Alt+R",
        "slot_0": "Alt+Shift+0",
        "slot_3": "Alt+Shift+3",
    }
    lines = hotkey_sheet_lines(hotkeys)
    assert "Ctrl+Alt+T  작업 시간 보기" in lines
    assert not any("지금 창 작업" in line for line in lines)
    assert lines.count("Alt+Shift+0~8  맨 앞 창을 칸으로") == 1
    assert lines[-2:] == ["휠(띠 위)  위아래로 넘기기", "그룹 제목 누르기  그 그룹만 보기"]


def _row_widgets(bar):
    return [bar.rows.itemAt(i).widget() for i in range(bar.rows.count()) if bar.rows.itemAt(i).widget() is not None]


def test_sidebar_view_modes_group_select_and_scroll(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)

    class FakeManager:
        def __init__(self, state):
            self._state = state
            self.cfg = {"hotkeys": {"sidebar_view": "Ctrl+Alt+V", "sidebar_next": "Ctrl+Alt+PageDown", "sidebar_prev": "Ctrl+Alt+PageUp"}}

        def screen(self):
            return qapp.primaryScreen()

        def dashboard_state(self):
            return self._state

        def side_bar_activate(self, item):
            pass

        def open_dashboard(self):
            pass

    state = {
        "groups": [
            {"name": "홈페이지", "cards": [{"name": "165", "kind": "run"}, {"name": "166", "kind": "done"}]},
            {"name": "투자", "cards": [{"name": "173", "kind": "idle"}]},
            {"name": "미분류", "cards": [{"name": f"1{i:02d}", "kind": "idle"} for i in range(50)]},
        ],
        "todo": [],
    }
    bar = SideBar(FakeManager(state))
    try:
        bar.show()
        bar.setFixedHeight(360)
        qapp.processEvents()
        qapp.processEvents()

        # 전체보기: 모든 그룹 펼침 + 스크롤 유지
        assert bar.view_mode == "all"
        assert bar.view_btn.text() == "전체"
        assert len([w for w in _row_widgets(bar) if isinstance(w, CardRow)]) == 53
        vbar = bar.scroll.verticalScrollBar()
        assert vbar.maximum() > 0
        vbar.setValue(180)
        bar.refresh()
        qapp.processEvents()
        assert vbar.value() == 180

        # 그룹별보기 전환: 없는 open_group 이면 첫 그룹만 열림
        bar.open_group = "지워진그룹"
        bar.toggle_view_mode()
        qapp.processEvents()
        assert bar.view_mode == "group"
        assert bar.view_btn.text() == "그룹"
        assert bar.open_group == "홈페이지"
        headers = [w for w in _row_widgets(bar) if isinstance(w, GroupHeader)]
        cards = [w for w in _row_widgets(bar) if isinstance(w, CardRow)]
        assert len(headers) == 3 and len(cards) == 2
        assert headers[0].text() == "▾ 홈페이지"
        assert headers[1].text().startswith("▸ 투자  1  💤1")
        assert headers[2].text().startswith("▸ 미분류  50  💤50")

        # 다른 그룹 선택 + 열린 그룹 재클릭 유지
        bar.select_group("투자")
        qapp.processEvents()
        cards = [w for w in _row_widgets(bar) if isinstance(w, CardRow)]
        assert bar.open_group == "투자" and len(cards) == 1
        bar.select_group("투자")
        assert bar.open_group == "투자"

        # 다음/이전 그룹 이동(빙 돎)
        bar.move_group(-1)
        assert bar.open_group == "홈페이지"
        bar.move_group(-1)
        assert bar.open_group == "미분류"

        # 접힌 폭(52px): 제목은 안 그리되 열린 그룹 카드만 그림
        bar.select_group("홈페이지")
        bar.toggle_width()
        qapp.processEvents()
        assert bar.view_btn.text() == "≡" or bar.view_btn.text() == "▤"
        assert bar.view_btn.text() == "▤"
        assert len([w for w in _row_widgets(bar) if isinstance(w, GroupHeader)]) == 0
        assert len([w for w in _row_widgets(bar) if isinstance(w, CardRow)]) == 2
    finally:
        bar.close()
        qapp.processEvents()


def test_sidebar_prefers_recent_dashboard_state_when_server_off(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)
    calls = {"recent": 0, "full": 0}

    class FakeManager:
        dashboard = None

        def screen(self):
            return qapp.primaryScreen()

        def recent_dashboard_state(self):
            calls["recent"] += 1
            return {"groups": [{"name": "G1", "cards": [{"key": "P1", "name": "161", "kind": "run"}]}], "todo": []}

        def dashboard_state(self):
            calls["full"] += 1
            return {"groups": [], "todo": []}

        def side_bar_activate(self, item):
            pass

        def open_dashboard(self):
            pass

    bar = SideBar(FakeManager())
    try:
        bar.refresh()
        assert calls["recent"] >= 1 and calls["full"] == 0
    finally:
        bar.close()
        qapp.processEvents()



def test_hotkey_sheet_poll_and_chrome_profiles_hotkeys(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)
    import chrome_profiles as cp

    assert cp.parse_hotkey("Ctrl+Alt+PageDown") == (0x4003, cp._VK.VK_NEXT)
    assert cp.parse_hotkey("Ctrl+Alt+PageUp") == (0x4003, cp._VK.VK_PRIOR)
    assert len(set(cp.HOTKEY_IDS.values())) == len(cp.HOTKEY_IDS)
    for key in ("sidebar_view", "sidebar_next", "sidebar_prev"):
        assert key in cp.DEFAULT_HOTKEYS and key in cp.HOTKEY_IDS

    class FakeManager:
        cfg = {"hotkeys": dict(cp.DEFAULT_HOTKEYS)}
        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self): return {"groups": [{"name": "G1", "cards": []}, {"name": "G2", "cards": []}], "todo": []}
        def side_bar_activate(self, item): pass
        def open_dashboard(self): pass

    bar = SideBar(FakeManager())
    try:
        sheet = bar.hotkey_sheet
        sheet._poll(now=10.0, key_state=(True, False))
        assert not sheet.isVisible()
        sheet._poll(now=10.75, key_state=(True, False))
        assert sheet.isVisible()
        sheet._poll(now=10.85, key_state=(False, False))
        assert not sheet.isVisible()

        bar.set_alt_sheet_enabled(False)
        sheet._poll(now=11.0, key_state=(True, False))
        sheet._poll(now=12.0, key_state=(True, False))
        assert not sheet.isVisible()

        # 기존 cfg["hotkeys"] 에 새 단축키가 없을 때 apply_cfg_defaults 가 기본값을 채우는지 확인
        dummy_mgr = type("DummyMgr", (), {"cfg": {"hotkeys": {"show": "Ctrl+Shift+F9"}}})()
        cp.Manager.apply_cfg_defaults(dummy_mgr)
        assert dummy_mgr.cfg["hotkeys"]["show"] == "Ctrl+Shift+F9"
        assert dummy_mgr.cfg["hotkeys"]["sidebar_view"] == "Ctrl+Alt+V"
        assert dummy_mgr.cfg["hotkeys"]["sidebar_next"] == "Ctrl+Alt+PageDown"
        assert dummy_mgr.cfg["hotkeys"]["sidebar_prev"] == "Ctrl+Alt+PageUp"

        # on_hotkey 에서 숨겨진 띠를 먼저 보이게 한 뒤 보기/이동 처리
        class FakeBox:
            def __init__(self): self.checked = False
            def isChecked(self): return self.checked
            def setChecked(self, v):
                self.checked = v
                bar.show() if v else bar.hide()

        bar.hide()
        dummy_mgr.side_bar = bar
        dummy_mgr.side_bar_box = FakeBox()
        dummy_mgr.foreground_key = lambda: None
        cp.Manager.on_hotkey(dummy_mgr, cp.HOTKEY_IDS["sidebar_view"])
        assert bar.isVisible() and bar.view_mode == "group"
        cp.Manager.on_hotkey(dummy_mgr, cp.HOTKEY_IDS["sidebar_next"])
        assert bar.open_group == "G2"
        cp.Manager.on_hotkey(dummy_mgr, cp.HOTKEY_IDS["sidebar_prev"])
        assert bar.open_group == "G1"
    finally:
        bar.close()
        qapp.processEvents()


def test_sidebar_prefers_recent_dashboard_state_when_server_off(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)
    calls = {"recent": 0, "full": 0}

    class FakeManager:
        dashboard = None

        def screen(self):
            return qapp.primaryScreen()

        def recent_dashboard_state(self):
            calls["recent"] += 1
            return {"groups": [{"name": "G1", "cards": [{"key": "P1", "name": "161", "kind": "run"}]}], "todo": []}

        def dashboard_state(self):
            calls["full"] += 1
            return {"groups": [], "todo": []}

        def side_bar_activate(self, item):
            pass

        def open_dashboard(self):
            pass

    bar = SideBar(FakeManager())
    try:
        bar.refresh()
        assert calls["recent"] >= 1 and calls["full"] == 0
    finally:
        bar.close()
        qapp.processEvents()



def test_sidebar_group_header_menu_reorders_and_follows_order(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QMenu
    import chrome_profiles as cp

    class FakeManager:
        def __init__(self):
            self.calls = []
            self._state = {
                "groups": [
                    {"name": "미분류", "cards": [{"name": "160", "kind": "idle"}]},
                    {"name": "깃허브", "cards": [{"name": "165", "kind": "run"}]},
                    {"name": "홈페이지", "cards": [{"name": "166", "kind": "done"}]},
                ],
                "todo": [],
            }

        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self): return self._state
        def side_bar_activate(self, item): pass
        def open_dashboard(self): pass

        def move_group_order(self, name: str, where: str):
            self.calls.append((name, where))
            names = [g["name"] for g in self._state["groups"]]
            by_name = {g["name"]: g for g in self._state["groups"]}
            self._state["groups"] = [by_name[n] for n in cp.reorder(names, name, where)]

    mgr = FakeManager()
    bar = SideBar(mgr)
    try:
        bar.show()
        qapp.processEvents()
        headers = [w for w in _row_widgets(bar) if isinstance(w, GroupHeader)]
        assert [h.group_name for h in headers] == ["미분류", "깃허브", "홈페이지"]

        captured = []
        trigger_text = "맨 아래로"

        class FakeMenu(QMenu):
            def exec(self_menu, *_args):
                captured.append([(a.text(), a.isEnabled()) for a in self_menu.actions()])
                for a in self_menu.actions():
                    if a.text() == trigger_text:
                        a.trigger()
                        break
                return None

        monkeypatch.setattr(side_bar, "QMenu", FakeMenu)
        headers[0].customContextMenuRequested.emit(QPoint(4, 4))
        qapp.processEvents()

        assert captured[0] == [("위로", False), ("아래로", True), ("맨 위로", False), ("맨 아래로", True)]
        assert mgr.calls == [("미분류", "bottom")]
        headers = [w for w in _row_widgets(bar) if isinstance(w, GroupHeader)]
        assert [h.group_name for h in headers] == ["깃허브", "홈페이지", "미분류"]

        # 그룹별보기 전환 후에도 바뀐 순서를 따르고 step_group(move_group) 도 그 순서를 따른다
        bar.toggle_view_mode()
        qapp.processEvents()
        headers = [w for w in _row_widgets(bar) if isinstance(w, GroupHeader)]
        assert [h.group_name for h in headers] == ["깃허브", "홈페이지", "미분류"]
        assert bar.open_group == "깃허브"
        bar.move_group(1)
        assert bar.open_group == "홈페이지"

        trigger_text = "위로"
        headers = [w for w in _row_widgets(bar) if isinstance(w, GroupHeader)]
        headers[2].customContextMenuRequested.emit(QPoint(4, 4))
        qapp.processEvents()
        assert mgr.calls[-1] == ("미분류", "up")
        headers = [w for w in _row_widgets(bar) if isinstance(w, GroupHeader)]
        assert [h.group_name for h in headers] == ["깃허브", "미분류", "홈페이지"]
    finally:
        bar.close()
        qapp.processEvents()


def test_sidebar_prefers_recent_dashboard_state_when_server_off(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)
    calls = {"recent": 0, "full": 0}

    class FakeManager:
        dashboard = None

        def screen(self):
            return qapp.primaryScreen()

        def recent_dashboard_state(self):
            calls["recent"] += 1
            return {"groups": [{"name": "G1", "cards": [{"key": "P1", "name": "161", "kind": "run"}]}], "todo": []}

        def dashboard_state(self):
            calls["full"] += 1
            return {"groups": [], "todo": []}

        def side_bar_activate(self, item):
            pass

        def open_dashboard(self):
            pass

    bar = SideBar(FakeManager())
    try:
        bar.refresh()
        assert calls["recent"] >= 1 and calls["full"] == 0
    finally:
        bar.close()
        qapp.processEvents()


def test_sidebar_group_header_menu_open_recent_and_close(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QMenu

    class FakeManager:
        def __init__(self):
            self.calls = []
            self._state = {
                "groups": [
                    {"name": "깃허브", "cards": [{"key": "Profile 1", "name": "165", "kind": "run"},
                                                   {"key": "Profile 2", "name": "166", "kind": "idle"}]},
                    {"name": "빈그룹", "cards": []},
                    {"name": "홈페이지", "cards": [{"key": "Profile 3", "name": "167", "kind": "done"}]},
                ],
                "todo": [],
            }
            self._keys = {"깃허브": ["Profile 1", "Profile 2"], "빈그룹": [], "홈페이지": ["Profile 3"]}
            self._hwnds = {"group:깃허브": [101, 102], "group:빈그룹": [], "group:홈페이지": []}

        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self): return self._state
        def side_bar_activate(self, item): pass
        def open_dashboard(self): pass
        def group_profile_keys(self, name: str): return list(self._keys.get(name, []))
        def work_windows(self, wkey: str): return list(self._hwnds.get(wkey, []))
        def open_profiles(self, keys): self.calls.append(("open_profiles", list(keys)))
        def open_and_enter_recent(self, keys): self.calls.append(("open_and_enter_recent", list(keys)))
        def confirm_close(self, hwnds, scope): self.calls.append(("confirm_close", list(hwnds), scope))
        def move_group_order(self, name: str, where: str): self.calls.append(("move", name, where))

    mgr = FakeManager()
    bar = SideBar(mgr)
    try:
        bar.show()
        qapp.processEvents()

        captured = []
        trigger_text = None

        class FakeMenu(QMenu):
            def exec(self_menu, *_args):
                captured.append([(("<sep>" if a.isSeparator() else a.text()), a.isEnabled()) for a in self_menu.actions()])
                if trigger_text:
                    for a in self_menu.actions():
                        if a.text() == trigger_text:
                            a.trigger()
                            break
                return None

        monkeypatch.setattr(side_bar, "QMenu", FakeMenu)

        # 전체보기(펼친 헤더): 순서·글·숫자·실행 확인
        headers = [w for w in _row_widgets(bar) if isinstance(w, GroupHeader)]
        for text in ("▶ 그룹 열기 (2개)", "▶ 그룹 열고 최근 대화로 (2개)", "✕ 그룹 창 모두 닫기 (2개)"):
            trigger_text = text
            headers[0].customContextMenuRequested.emit(QPoint(4, 4))
            qapp.processEvents()

        assert captured[0] == [
            ("▶ 그룹 열기 (2개)", True),
            ("▶ 그룹 열고 최근 대화로 (2개)", True),
            ("✕ 그룹 창 모두 닫기 (2개)", True),
            ("<sep>", True),
            ("위로", False),
            ("아래로", True),
            ("맨 위로", False),
            ("맨 아래로", True),
        ]
        assert mgr.calls == [
            ("open_profiles", ["Profile 1", "Profile 2"]),
            ("open_and_enter_recent", ["Profile 1", "Profile 2"]),
            ("confirm_close", [101, 102], "'깃허브' 그룹의 창"),
        ]

        # 빈 그룹: n=0, m=0 이면 열기·닫기 모두 흐림
        captured.clear()
        trigger_text = None
        headers[1].customContextMenuRequested.emit(QPoint(4, 4))
        qapp.processEvents()
        assert captured[0][:4] == [
            ("▶ 그룹 열기 (0개)", False),
            ("▶ 그룹 열고 최근 대화로 (0개)", False),
            ("✕ 그룹 창 모두 닫기 (0개)", False),
            ("<sep>", True),
        ]

        # 그룹별보기에서 접힌 헤더(▸ 깃허브)에도 같은 메뉴·동작, 열린 그룹(▾ 홈페이지)은 닫기만 흐림
        bar.select_group("홈페이지")
        qapp.processEvents()
        headers = [w for w in _row_widgets(bar) if isinstance(w, GroupHeader)]
        assert headers[0].opened is False and headers[2].opened is True
        captured.clear()
        mgr.calls.clear()
        trigger_text = "▶ 그룹 열기 (2개)"
        headers[0].customContextMenuRequested.emit(QPoint(4, 4))
        qapp.processEvents()
        assert captured[0][:3] == [
            ("▶ 그룹 열기 (2개)", True),
            ("▶ 그룹 열고 최근 대화로 (2개)", True),
            ("✕ 그룹 창 모두 닫기 (2개)", True),
        ]
        assert mgr.calls == [("open_profiles", ["Profile 1", "Profile 2"])]

        captured.clear()
        trigger_text = None
        headers[2].customContextMenuRequested.emit(QPoint(4, 4))
        qapp.processEvents()
        assert captured[0][:3] == [
            ("▶ 그룹 열기 (1개)", True),
            ("▶ 그룹 열고 최근 대화로 (1개)", True),
            ("✕ 그룹 창 모두 닫기 (0개)", False),
        ]

        # 52px 접힌 폭에서는 그룹 제목 줄 자체가 없어 메뉴도 없음
        bar.toggle_width()
        qapp.processEvents()
        assert [w for w in _row_widgets(bar) if isinstance(w, GroupHeader)] == []
        bar.toggle_width()
        qapp.processEvents()

        # 매니저에 일부 메서드만 있으면 있는 항목만 보이고 구분선도 안 붙음
        class PartialManager:
            def screen(self): return qapp.primaryScreen()
            def dashboard_state(self): return {"groups": [{"name": "G1", "cards": []}], "todo": []}
            def side_bar_activate(self, item): pass
            def open_dashboard(self): pass
            def group_profile_keys(self, name: str): return ["Profile 1"]
            def open_profiles(self, keys): pass

        bar2 = SideBar(PartialManager())
        try:
            bar2.show()
            qapp.processEvents()
            captured.clear()
            h2 = [w for w in _row_widgets(bar2) if isinstance(w, GroupHeader)][0]
            h2.customContextMenuRequested.emit(QPoint(4, 4))
            qapp.processEvents()
            assert captured == [[("▶ 그룹 열기 (1개)", True)]]
        finally:
            bar2.close()
            qapp.processEvents()
    finally:
        bar.close()
        qapp.processEvents()


def test_card_line_ask_text_and_first_title_tooltip():
    line = card_line({
        "kind": "ask",
        "name": "178",
        "chat_title": "#293 검토 · #294 · ISSUE-017",
        "first_title": "PR289 검토 · T128 GitHub 레포지토리 충돌 확인",
        "ask_text": "accounts --refresh 가 의도한 동작인지 알려 주세요",
        "kind_note": "질문으로 끝남",
    })
    assert line["text"] == "❓ 178 · #293 검토 · #294 · ISSUE-017"
    tip_lines = line["tooltip"].splitlines()
    assert tip_lines[1] == "물음: accounts --refresh 가 의도한 동작인지 알려 주세요"
    assert "처음 일: PR289 검토 · T128 GitHub 레포지토리 충돌 확인" in line["tooltip"]


def test_card_line_finished_icon_tooltip_and_priority():
    done_line = card_line({
        "kind": "done",
        "name": "175",
        "chat_title": "PR #289 검토",
        "finished": True,
        "finish_note": "더 시키신 작업 다 끝남",
        "kind_note": "시킨 일 끝남 — 더 시키신 작업 다 끝남",
    })
    assert done_line["icon"] == "✅"
    assert done_line["kind"] == "done"
    assert "끝남: 더 시키신 작업 다 끝남" in done_line["tooltip"]

    # 기존 아이콘 규칙(❓·⏸)이 우선
    assert card_line({"kind": "ask", "finished": True, "finish_note": "끝"})["icon"] == "❓"
    assert card_line({"kind": "stopped", "pause": "11:00 풀림", "finished": True, "finish_note": "끝"})["icon"] == "⏸"


def test_closed_window_with_done_title_shows_done():
    """ISSUE-160: 닫힌 창도 대화 제목 끝 ✅ 면 트리처럼 끝남. 소진·열린 창은 그대로."""
    recent = {"recent": {"title": "PR #12 검토 ✅"}}
    assert card_line({"kind": "idle", "open": False, **recent})["icon"] == "✅"
    assert card_line({"kind": "idle", "open": False, "recent": {"title": "PR #12 검토"}})["icon"] == "💤"
    assert card_line({"kind": "idle", "open": True, "recent": {"title": "정리 ✅"}})["icon"] == "💤"
    assert card_line({"kind": "run", "open": True, **recent})["icon"] == "✍"
    assert card_line({"kind": "stopped", "open": False, "pause": "11:00 풀림", **recent})["icon"] == "⏸"
    closed = {"closed": {"state": "asking", "title": "하던 일"}}   # 닫을 때 적은 제목이 먼저
    assert card_line({"kind": "idle", "open": False, **closed, **recent})["kind"] != "done"


def _mouse_event(kind, widget, local_pos, buttons=None):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    lp = QPointF(local_pos)
    gp = QPointF(widget.mapToGlobal(local_pos))
    btn = Qt.MouseButton.LeftButton
    btns = btn if buttons is None else buttons
    return QMouseEvent(kind, lp, gp, btn, btns, Qt.KeyboardModifier.NoModifier)


def test_sidebar_card_drag_reorders_and_short_click_activates(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)
    from PySide6.QtCore import QEvent, QPoint, Qt
    from PySide6.QtWidgets import QApplication
    from side_bar import CardRow

    class FakeManager:
        def __init__(self):
            self.activated = []
            self.moves = []
            self._state = {
                "groups": [
                    {
                        "name": "G1",
                        "cards": [
                            {"key": "Profile 1", "name": "161", "kind": "idle"},
                            {"key": "Profile 2", "name": "162", "kind": "run"},
                            {"key": "Profile 3", "name": "163", "kind": "done"},
                        ],
                    },
                    {
                        "name": "G2",
                        "cards": [
                            {"key": "Profile 4", "name": "164", "kind": "idle"},
                        ],
                    },
                ],
                "todo": [],
            }

        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self): return self._state
        def side_bar_activate(self, item): self.activated.append(item["key"])
        def open_dashboard(self): pass

        def move_profile_order(self, key: str, target_key: str, where: str) -> bool:
            self.moves.append((key, target_key, where))
            moved = None
            for g in self._state["groups"]:
                for idx, c in enumerate(g["cards"]):
                    if c["key"] == key:
                        moved = g["cards"].pop(idx)
                        break
            if moved is None:
                return False
            for g in self._state["groups"]:
                for idx, c in enumerate(g["cards"]):
                    if c["key"] == target_key:
                        g["cards"].insert(idx if where == "before" else idx + 1, moved)
                        return True
            return False

    def card_rows(bar):
        return [w for w in _row_widgets(bar) if isinstance(w, CardRow)]

    mgr = FakeManager()
    bar = SideBar(mgr)
    try:
        bar.show()
        qapp.processEvents()
        rows = card_rows(bar)
        assert [r.card_key for r in rows] == ["Profile 1", "Profile 2", "Profile 3", "Profile 4"]

        # 1) 짧은 클릭(조금 움직여도 startDragDistance 미만): 예전처럼 창 앞으로, 순서 안 바뀜
        r1 = rows[0]
        p_start = QPoint(8, r1.height() // 2)
        tiny_dx = max(1, QApplication.startDragDistance() - 2)
        r1.mousePressEvent(_mouse_event(QEvent.Type.MouseButtonPress, r1, p_start))
        r1.mouseMoveEvent(_mouse_event(QEvent.Type.MouseMove, r1, p_start + QPoint(0, tiny_dx)))
        r1.mouseReleaseEvent(_mouse_event(QEvent.Type.MouseButtonRelease, r1, p_start + QPoint(0, tiny_dx), Qt.MouseButton.NoButton))
        qapp.processEvents()
        assert mgr.activated == ["Profile 1"]
        assert mgr.moves == []
        assert [r.card_key for r in card_rows(bar)] == ["Profile 1", "Profile 2", "Profile 3", "Profile 4"]

        # 2) 같은 그룹 안 아래로 끌기: Profile 1 → Profile 2 뒤
        rows = card_rows(bar)
        r1, r2 = rows[0], rows[1]
        p_press = QPoint(8, r1.height() // 2)
        r2_bottom_global = r2.mapToGlobal(QPoint(8, r2.height() - 2))
        p_drop_local = r1.mapFromGlobal(r2_bottom_global)
        r1.mousePressEvent(_mouse_event(QEvent.Type.MouseButtonPress, r1, p_press))
        r1.mouseMoveEvent(_mouse_event(QEvent.Type.MouseMove, r1, p_drop_local))
        qapp.processEvents()
        assert bar._dragging is True
        assert bar._drop_line.isVisible() is True
        r1.mouseReleaseEvent(_mouse_event(QEvent.Type.MouseButtonRelease, r1, p_drop_local, Qt.MouseButton.NoButton))
        qapp.processEvents()
        assert bar._dragging is False
        assert bar._drop_line.isVisible() is False
        assert mgr.activated == ["Profile 1"]
        assert mgr.moves == [("Profile 1", "Profile 2", "after")]
        assert [r.card_key for r in card_rows(bar)] == ["Profile 2", "Profile 1", "Profile 3", "Profile 4"]

        # 3) 다른 그룹 줄 위로 끌기: Profile 3(G1) → Profile 4(G2) 앞
        rows = card_rows(bar)
        r3, r4 = rows[2], rows[3]
        p_press3 = QPoint(8, r3.height() // 2)
        r4_top_global = r4.mapToGlobal(QPoint(8, 2))
        p_drop3 = r3.mapFromGlobal(r4_top_global)
        r3.mousePressEvent(_mouse_event(QEvent.Type.MouseButtonPress, r3, p_press3))
        r3.mouseMoveEvent(_mouse_event(QEvent.Type.MouseMove, r3, p_drop3))
        r3.mouseReleaseEvent(_mouse_event(QEvent.Type.MouseButtonRelease, r3, p_drop3, Qt.MouseButton.NoButton))
        qapp.processEvents()
        assert mgr.moves[-1] == ("Profile 3", "Profile 4", "before")
        assert [r.card_key for r in card_rows(bar) if r.group_name == "G2"] == ["Profile 3", "Profile 4"]
    finally:
        bar.close()
        qapp.processEvents()


def test_sidebar_card_drag_defers_refresh_until_drop(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)
    from PySide6.QtCore import QEvent, QPoint, Qt
    from PySide6.QtWidgets import QApplication
    from side_bar import CardRow

    class FakeManager:
        def __init__(self):
            self.reads = 0
            self.moves = []
            self.activated = []
            self._state = {
                "groups": [{"name": "G1", "cards": [
                    {"key": f"Profile {i}", "name": f"{160 + i}", "kind": "idle"}
                    for i in range(1, 50)
                ]}],
                "todo": [],
            }

        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self):
            self.reads += 1
            return self._state
        def side_bar_activate(self, item): self.activated.append(item["key"])
        def open_dashboard(self): pass
        def move_profile_order(self, key: str, target_key: str, where: str) -> bool:
            self.moves.append((key, target_key, where))
            return False

    mgr = FakeManager()
    bar = SideBar(mgr)
    try:
        bar.show()
        bar.setFixedHeight(260)
        qapp.processEvents()
        qapp.processEvents()
        vbar = bar.scroll.verticalScrollBar()
        vbar.setValue(min(80, vbar.maximum()))
        qapp.processEvents()
        saved_scroll = vbar.value()
        assert saved_scroll > 0
        reads_before = mgr.reads

        r0 = [w for w in _row_widgets(bar) if isinstance(w, CardRow)][0]
        p_press = QPoint(8, r0.height() // 2)
        p_drag = p_press + QPoint(0, QApplication.startDragDistance() + 10)
        r0.mousePressEvent(_mouse_event(QEvent.Type.MouseButtonPress, r0, p_press))
        r0.mouseMoveEvent(_mouse_event(QEvent.Type.MouseMove, r0, p_drag))
        assert bar._dragging is True

        # 끄는 동안 들어온 refresh() 는 미뤄지고, 위젯도 교체되지 않음
        bar.refresh()
        bar.refresh()
        assert mgr.reads == reads_before
        assert bar._refresh_pending is True

        # 자기 자신 위로 돌아와 놓으면 순서 변경 없이 미뤄 둔 refresh 를 한 번만 실행하고 스크롤 유지
        r0.mouseMoveEvent(_mouse_event(QEvent.Type.MouseMove, r0, p_press))
        r0.mouseReleaseEvent(_mouse_event(QEvent.Type.MouseButtonRelease, r0, p_press, Qt.MouseButton.NoButton))
        qapp.processEvents()
        assert bar._dragging is False
        assert bar._refresh_pending is False
        assert mgr.reads == reads_before + 1
        assert mgr.moves == []
        assert mgr.activated == []
        assert vbar.value() == saved_scroll
    finally:
        bar.close()
        qapp.processEvents()


def test_count_line():
    from side_bar import count_line

    groups = [
        {
            "name": "홈페이지",
            "cards": [
                {"name": "1", "open": True, "kind": "run"},
                {"name": "2", "open": True, "kind": "run"},
                {"name": "3", "open": True, "kind": "ask"},
                {"name": "4", "open": True, "kind": "done"},
                {"name": "5", "open": False, "kind": "run"},   # 닫힌 창 제외
                {"name": "6", "open": True, "kind": "idle"},   # idle 제외
            ],
        },
        {
            "name": "미분류",
            "cards": [
                {"name": "9", "open": True, "kind": "run"},
                {"name": "10", "open": True, "kind": "ask"},
            ],
        },
        {
            "name": "투자",
            "cards": [
                {"name": "7", "open": True, "kind": "done"},
                {"name": "8", "kind": "ask"},                  # open 없음 제외
            ],
        },
    ]
    assert count_line(groups) == "일함 2 · 기다림 1 · 쉼 2"
    assert count_line([]) == "일함 0 · 기다림 0 · 쉼 0"
    assert count_line(None) == "일함 0 · 기다림 0 · 쉼 0"


def test_failure_lines_grouped():
    from side_bar import failure_lines

    assert failure_lines([]) == []
    items = [
        {"id": "이어서:187:1", "feature": "이어서", "text": "이어서 못 함", "names": ["187"], "count": 1},
        {"id": "이어서:직장:2", "feature": "이어서", "text": "이어서 못 함", "names": ["직장"], "count": 1},
        {"id": "이어서:187:3", "feature": "이어서", "text": "이어서 못 함", "names": ["187"], "count": 2},
        {"id": "맡기기:172:4", "feature": "맡기기", "text": "맡기기 실패", "names": ["172"], "count": 1},
    ]
    lines = failure_lines(items)
    assert len(lines) == 2
    assert lines[0]["text"] == "! 이어서 못 함 4 — 187, 직장"
    assert lines[0]["names"] == ["187", "직장"]
    assert lines[0]["ids"] == ["이어서:187:1", "이어서:직장:2", "이어서:187:3"]
    assert lines[1]["text"] == "! 맡기기 실패 1 — 172"

    five = [{"id": str(n), "feature": "이어서", "text": "이어서 못 함", "names": [str(n)], "count": 1} for n in range(160, 165)]
    assert failure_lines(five)[0]["text"] == "! 이어서 못 함 5 — 160, 161, 162 외 2"

    # 최대 3줄, 넘치면 마지막 줄 끝에 '… 외 n'
    many = [
        {"id": f"f{i}:a:{i}", "feature": f"기능{i}", "text": f"기능{i} 실패", "names": [f"a{i}"], "count": 1}
        for i in range(5)
    ]
    over = failure_lines(many)
    assert len(over) == 3
    assert over[0]["text"] == "! 기능0 실패 1 — a0"
    assert over[1]["text"] == "! 기능1 실패 1 — a1"
    assert over[2]["text"] == "! 기능2 실패 1 — a2 … 외 2"


def test_sidebar_failure_row_hidden_when_empty(qapp, tmp_path, monkeypatch):
    import failure_watch as fw

    _isolated_settings(monkeypatch, tmp_path)
    fw.reset()

    class FakeManager:
        def __init__(self):
            self.signals = []
            self._state = {
                "groups": [
                    {"name": "홈페이지", "cards": [{"key": "P1", "name": "187", "open": True, "kind": "run"}]},
                    {"name": "미분류", "cards": [{"key": "P2", "name": "999", "open": True, "kind": "ask"}]},
                ],
                "todo": [],
            }

        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self): return self._state
        def side_bar_activate(self, item): pass
        def open_dashboard(self): pass
        def confirm_signal(self, issue, text): self.signals.append((issue, text))

    mgr = FakeManager()
    bar = SideBar(mgr)
    try:
        bar.show()
        qapp.processEvents()
        # 숫자 줄이 굴림 칸 위에 놓여 있고 실패가 없으면 줄도 빈 자리도 없다
        assert bar.layout.indexOf(bar.count_label) < bar.layout.indexOf(bar.scroll)
        assert bar.layout.indexOf(bar.failure_box) < bar.layout.indexOf(bar.scroll)
        assert bar.count_label.isVisible() is True
        assert bar.count_label.text() == "일함 1 · 기다림 0 · 쉼 0"
        assert bar.failure_box.isVisible() is False
        assert bar.failure_layout.count() == 0
        assert [s for s in mgr.signals if s[0] == 183] == []

        # 새 실패가 뜨면 단추 생성 + confirm_signal(183, ...) 1회
        import time
        fw.note("소진으로 연 창 이어서 못 함", ["187 (u@e.com) — 오류"], now=time.time())
        bar.refresh()
        qapp.processEvents()
        assert bar.failure_box.isVisible() is True
        assert bar.failure_layout.count() == 1
        btn1 = bar.failure_layout.itemAt(0).widget()
        assert btn1.text() == "! 이어서 못 함 1 — 187"
        assert [s for s in mgr.signals if s[0] == 183] == [(183, "실패 알림 띠에 뜸: 이어서 187")]

        # 같은 내용으로 다시 그려도(3초 갱신) 단추를 새로 만들지 않고 신호도 다시 안 냄
        bar.refresh()
        qapp.processEvents()
        btn2 = bar.failure_layout.itemAt(0).widget()
        assert btn2 is btn1
        assert [s for s in mgr.signals if s[0] == 183] == [(183, "실패 알림 띠에 뜸: 이어서 187")]
    finally:
        fw.reset()
        bar.close()
        qapp.processEvents()


def test_sidebar_failure_row_click_and_ack(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QMenu
    import failure_watch as fw
    import chrome_profiles as cp

    _isolated_settings(monkeypatch, tmp_path)
    fw.reset()

    class FakeManager:
        def __init__(self):
            self.activated = []
            self.dashboard_opened = 0
            self.reports = []
            self.signals = []
            self.keys = {"187": "Profile 1"}
            self._state = {
                "groups": [
                    {
                        "name": "홈페이지",
                        "cards": [
                            {"key": "Profile 1", "name": "187", "open": True, "hwnd": 555, "kind": "run"},
                        ],
                    }
                ],
                "todo": [],
            }

        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self): return self._state
        def key_of_short_name(self, name): return self.keys.get(name)
        def side_bar_activate(self, item): self.activated.append(item)
        def open_dashboard(self): self.dashboard_opened += 1
        def make_problem_report(self, note=None, ask=True): self.reports.append((note, ask))
        def confirm_signal(self, issue, text): self.signals.append((issue, text))

    # 매니저 key_of_short_name 단위 검증
    dummy = type("Dummy", (), {
        "profile_info": {"Profile 1": {"sid": "s1"}, "memo:1": {"sid": "m1"}},
        "cfg": {"worker_names": {"s1": "claude-web-187"}},
        "is_memo": lambda self, k: k.startswith("memo:"),
        "sid": lambda self, k: self.profile_info[k]["sid"],
        "short_name": lambda self, sid: self.cfg["worker_names"].get(sid, sid),
        "profile_display_name": lambda self, k: "표시이름",
    })()
    assert cp.Manager.key_of_short_name(dummy, "187") == "Profile 1"
    assert cp.Manager.key_of_short_name(dummy, "daily") is None

    mgr = FakeManager()
    bar = SideBar(mgr)
    try:
        import time
        now = time.time()
        fw.note("소진으로 연 창 이어서 못 함", ["187 (u@e.com) — 오류"], now=now)
        fw.note("소진으로 연 창 이어서 못 함", ["직장 (u@e.com) — 오류"], now=now + 1)
        fw.check_tasks([{"name": "daily", "result": 1, "last": "", "next": ""}], now=now + 2)
        bar.show()
        qapp.processEvents()

        assert bar.failure_layout.count() == 2
        btn_resume = bar.failure_layout.itemAt(0).widget()
        btn_task = bar.failure_layout.itemAt(1).widget()
        assert btn_resume.text() == "! 이어서 못 함 2 — 187, 직장"
        assert btn_task.text() == "! 예약 작업 실패 1 — daily"

        # 왼쪽 클릭(계정 있음): 첫 이름의 계정으로 side_bar_activate(열린 창 hwnd 포함), 현황판 안 엶
        btn_resume.click()
        assert mgr.activated == [{"key": "Profile 1", "name": "187", "hwnd": 555}]
        assert mgr.dashboard_opened == 0

        # 왼쪽 클릭(예약 작업 등 계정 없음): 아무것도 안 하고 풍선 도움말에 까닭만, 현황판 안 엶
        btn_task.click()
        assert len(mgr.activated) == 1
        assert mgr.dashboard_opened == 0
        assert "daily" in btn_task.toolTip() and "찾을 수 없습니다" in btn_task.toolTip()

        # 오른쪽 클릭 메뉴: 기록 모아 두기 / 알았음
        captured = []
        trigger_text = "기록 모아 두기"

        class FakeMenu(QMenu):
            def exec(self_menu, *_args):
                captured.append([a.text() for a in self_menu.actions()])
                for a in self_menu.actions():
                    if a.text() == trigger_text:
                        a.trigger()
                        break
                return None

        monkeypatch.setattr(side_bar, "QMenu", FakeMenu)
        btn_resume.customContextMenuRequested.emit(QPoint(4, 4))
        qapp.processEvents()
        assert captured[0] == ["알았음", "기록 모아 두기"]
        assert mgr.reports == [("실패: ! 이어서 못 함 2 — 187, 직장", False)]

        # '알았음'은 그 줄에 묶인 것만 지우고 다른 기능(예약 작업)은 남긴다
        trigger_text = "알았음"
        btn_resume.customContextMenuRequested.emit(QPoint(4, 4))
        qapp.processEvents()
        assert [x["feature"] for x in fw.active(now + 2)] == ["예약 작업"]
        assert bar.failure_layout.count() == 1
        assert bar.failure_layout.itemAt(0).widget().text() == "! 예약 작업 실패 1 — daily"

        # 남은 예약 작업도 알았음 → 실패 칸 사라짐
        bar.failure_layout.itemAt(0).widget().customContextMenuRequested.emit(QPoint(4, 4))
        qapp.processEvents()
        assert fw.active(now + 2) == []
        assert bar.failure_box.isVisible() is False
    finally:
        fw.reset()
        bar.close()
        qapp.processEvents()


def test_sidebar_failure_collapsed(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QMenu
    import failure_watch as fw

    _isolated_settings(monkeypatch, tmp_path)
    fw.reset()

    class FakeManager:
        def __init__(self):
            self.signals = []
            self._state = {
                "groups": [{"name": "홈페이지", "cards": [{"key": "P1", "name": "187", "open": True, "kind": "run"}]}],
                "todo": [],
            }

        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self): return self._state
        def side_bar_activate(self, item): pass
        def open_dashboard(self): pass
        def confirm_signal(self, issue, text): self.signals.append((issue, text))

    mgr = FakeManager()
    bar = SideBar(mgr)
    try:
        import time
        now = time.time()
        fw.note("소진으로 연 창 이어서 못 함", ["187 — 오류"], now=now)
        fw.note("소진으로 연 창 이어서 못 함", ["직장 — 오류"], now=now + 1)
        fw.note("맡기기", ["실패 172 — 오류"], now=now + 2)
        fw.note("현황판 답 보내기", ["실패 173 — 오류"], now=now + 3)
        fw.check_tasks([{"name": "daily", "result": 1, "last": "", "next": ""}], now=now + 4)

        bar.show()
        qapp.processEvents()
        assert bar.count_label.isVisible() is True
        assert bar.failure_layout.count() == 3   # 펼친 띠는 최대 3줄
        assert "… 외 1" in bar.failure_layout.itemAt(2).widget().text()
        signals_before = len([s for s in mgr.signals if s[0] == 183])

        # 접힌 띠: 숫자 줄 숨기고, 4개 기능(총 5건)을 모두 합쳐 '!5' 하나만 표시
        bar.toggle_width()
        qapp.processEvents()
        assert bar.collapsed is True
        assert bar.count_label.isVisible() is False
        assert bar.failure_box.isVisible() is True
        assert bar.failure_layout.count() == 1
        collapsed_btn = bar.failure_layout.itemAt(0).widget()
        assert collapsed_btn.text() == "!5"
        # 이미 본 실패는 접어도 신호를 다시 보내지 않음
        assert len([s for s in mgr.signals if s[0] == 183]) == signals_before

        # 접힌 버튼의 알았음은 합쳐진 전체 실패를 모두 지움
        class FakeMenu(QMenu):
            def exec(self_menu, *_args):
                for a in self_menu.actions():
                    if a.text() == "알았음":
                        a.trigger()
                        break
                return None

        monkeypatch.setattr(side_bar, "QMenu", FakeMenu)
        collapsed_btn.customContextMenuRequested.emit(QPoint(4, 4))
        qapp.processEvents()
        assert fw.active(now + 4) == []
        assert bar.failure_box.isVisible() is False
    finally:
        fw.reset()
        bar.close()
        qapp.processEvents()


def test_ask_rows_oldest_first_and_limit():
    from side_bar import ask_rows

    cards = []
    since = {}
    for i in range(10):
        url = f"https://claude.ai/chat/{i}"
        cards.append({
            "key": f"P{i}",
            "name": f"{160 + i}",
            "open": True,
            "hwnd": 100 + i,
            "kind": "ask",
            "chat_url": url,
            "chat_title": f"대화 {i}",
            "ask_text": f"질문 {i}\n둘째 줄" if i % 2 == 0 else "",
        })
        since[url] = float(200 - i * 10)   # i=9 가 가장 오래 기다림(110), i=0 이 가장 최근(200)
    groups = [{"name": "개발", "cards": cards}]
    rows, more = ask_rows(groups, waiting=["https://claude.ai/chat/9"], snoozed={"https://claude.ai/chat/8": 500.0}, since=since, now=100.0, limit=8)
    assert len(rows) == 8 and more == 1   # 10개 중 snoozed 1개 제외 → 9개 → 8줄 + 외 1
    assert rows[0]["url"] == "https://claude.ai/chat/7"   # 가장 오래된(130) 대기 아닌 줄
    assert rows[0]["text"] == "? 167 대화 7"              # ask_text 없으면 대화 제목
    assert rows[1]["url"] == "https://claude.ai/chat/6"
    assert rows[1]["text"] == "? 166 질문 6 둘째 줄"      # ask_text 를 한 줄로 줄임
    # 가장 오래됐지만 waiting 인 9번은 맨 뒤(9번째)라 limit 8 밖 → limit=10 으로 보면 맨 아래에 ↑ 로 보임
    all_rows, all_more = ask_rows(groups, waiting=["https://claude.ai/chat/9"], snoozed={"https://claude.ai/chat/8": 500.0}, since=since, now=100.0, limit=10)
    assert all_more == 0 and len(all_rows) == 9
    assert all_rows[-1]["url"] == "https://claude.ai/chat/9"
    assert all_rows[-1]["waiting"] is True
    assert all_rows[-1]["text"].startswith("↑ 169 ")
    # snooze 30분이 지나면 다시 나타난다
    after_rows, _ = ask_rows(groups, waiting=[], snoozed={"https://claude.ai/chat/8": 500.0}, since=since, now=500.0, limit=10)
    assert any(r["url"] == "https://claude.ai/chat/8" for r in after_rows)


def test_ask_rows_exclude_done_and_unfiled():
    from side_bar import ask_rows

    groups = [
        {
            "name": "개발",
            "cards": [
                {"key": "P1", "name": "161", "open": True, "kind": "ask", "chat_url": "https://claude.ai/chat/1", "ask_text": "할까요?"},
                {"key": "P2", "name": "162", "open": True, "kind": "done", "chat_url": "https://claude.ai/chat/2", "ask_text": "끝남"},
                {"key": "P3", "name": "163", "open": True, "kind": "run", "chat_url": "https://claude.ai/chat/3"},
                {"key": "P4", "name": "164", "open": False, "kind": "ask", "chat_url": "https://claude.ai/chat/4", "ask_text": "닫힌 창"},
            ],
        },
        {
            "name": "미분류",
            "cards": [
                {"key": "P5", "name": "165", "open": True, "kind": "ask", "chat_url": "https://claude.ai/chat/5", "ask_text": "미분류"},
            ],
        },
    ]
    rows, more = ask_rows(groups, (), {}, {"https://claude.ai/chat/1": 10.0})
    assert more == 0
    assert [r["url"] for r in rows] == ["https://claude.ai/chat/1"]


def test_ask_row_opens_card_not_dashboard(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)

    class FakeQueue:
        def waiting_urls(self): return ["https://claude.ai/chat/wait"]

    class FakeManager:
        def __init__(self):
            self.opened_cards = []
            self.dashboard_opened = 0
            self.activated = []
            self.ask_since = {
                "https://claude.ai/chat/old": 10.0,
                "https://claude.ai/chat/new": 20.0,
                "https://claude.ai/chat/wait": 5.0,
            }
            self.ask_snoozed = {}
            self.send_queue = FakeQueue()
            self._state = {
                "groups": [
                    {
                        "name": "개발",
                        "cards": [
                            {"key": "P1", "name": "167", "open": True, "hwnd": 11, "kind": "ask",
                             "chat_url": "https://claude.ai/chat/old", "ask_text": "옛 주소 처리"},
                            {"key": "P2", "name": "168", "open": True, "hwnd": 12, "kind": "ask",
                             "chat_url": "https://claude.ai/chat/new", "chat_title": "새 기능"},
                            {"key": "P3", "name": "169", "open": True, "hwnd": 13, "kind": "ask",
                             "chat_url": "https://claude.ai/chat/wait", "chat_title": "기다림"},
                        ],
                    }
                ],
                "todo": [],
            }

        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self): return self._state
        def open_answer_card(self, url=None): self.opened_cards.append(url)
        def open_dashboard(self): self.dashboard_opened += 1
        def side_bar_activate(self, item): self.activated.append(item)

    mgr = FakeManager()
    bar = SideBar(mgr)
    try:
        bar.show()
        qapp.processEvents()
        # 옛 '할 일'·'현황판 열기' 위젯이 없어야 한다
        assert not hasattr(bar, "todo_title")
        assert not hasattr(bar, "todo_rows")
        assert not hasattr(bar, "extra")
        # 실패 줄 아래·계정 머리줄 위에 위치
        assert bar.layout.indexOf(bar.failure_box) < bar.layout.indexOf(bar.ask_box) < bar.layout.indexOf(bar.account_header)
        assert bar.ask_layout.count() == 3
        first_btn = bar.ask_layout.itemAt(0).widget()
        wait_btn = bar.ask_layout.itemAt(2).widget()
        assert first_btn.text() == "? 167 옛 주소 처리"
        assert wait_btn.text() == "↑ 169 기다림"
        first_btn.click()
        assert mgr.opened_cards == ["https://claude.ai/chat/old"]
        assert mgr.dashboard_opened == 0
        assert mgr.activated == []

        # 접힌 띠: 대기 중이 아닌 수만 '?2', 누르면 맨 위 것의 카드
        bar.toggle_width()
        qapp.processEvents()
        assert bar.ask_layout.count() == 1
        badge = bar.ask_layout.itemAt(0).widget()
        assert badge.text() == "?2"
        badge.click()
        assert mgr.opened_cards[-1] == "https://claude.ai/chat/old"
        assert mgr.dashboard_opened == 0
    finally:
        bar.close()
        qapp.processEvents()


def test_resume_row_calls_resume_spent(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)

    class FakeManager:
        def __init__(self):
            self.resumed = 0
            self.dashboard_opened = 0
            self.activated = []
            self._state = {
                "groups": [],
                "todo": [{"text": "▶ 소진됐다 풀린 3개 — 한꺼번에 이어서", "key": "", "hwnd": 0, "resume_all": 3}],
            }

        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self): return self._state
        def resume_spent_from_band(self): self.resumed += 1
        def open_dashboard(self): self.dashboard_opened += 1
        def side_bar_activate(self, item): self.activated.append(item)

    mgr = FakeManager()
    bar = SideBar(mgr)
    try:
        bar.show()
        qapp.processEvents()
        assert bar.layout.indexOf(bar.ask_box) < bar.layout.indexOf(bar.resume_btn) < bar.layout.indexOf(bar.account_header)
        assert bar.resume_btn.isVisible() is True
        assert bar.resume_btn.text() == "▶ 소진됐다 풀린 3개"
        bar.resume_btn.click()
        assert mgr.resumed == 1
        assert mgr.dashboard_opened == 0
        assert mgr.activated == []

        # resume_all 이 없으면 숨김
        mgr._state["todo"] = [{"text": "다른 안내", "key": "", "hwnd": 0}]
        bar.refresh()
        qapp.processEvents()
        assert bar.resume_btn.isVisible() is False
    finally:
        bar.close()
        qapp.processEvents()


def test_account_fold_remembered(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)

    class FakeManager:
        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self):
            return {"groups": [{"name": "G1", "cards": [{"key": "P1", "name": "161", "open": True, "kind": "run"}]}], "todo": []}
        def side_bar_activate(self, item): pass
        def open_dashboard(self): pass

    bar1 = SideBar(FakeManager())
    try:
        bar1.show()
        qapp.processEvents()
        assert bar1.accounts_open is True
        assert bar1.account_header.text() == "전체 계정 ▾"
        assert bar1.scroll.isVisible() is True

        bar1.account_header.click()
        qapp.processEvents()
        assert bar1.accounts_open is False
        assert bar1.account_header.text() == "전체 계정 ▸"
        assert bar1.scroll.isVisible() is False
    finally:
        bar1.close()
        qapp.processEvents()

    # 다시 만들어도 접힘 상태를 기억
    bar2 = SideBar(FakeManager())
    try:
        bar2.show()
        qapp.processEvents()
        assert bar2.accounts_open is False
        assert bar2.account_header.text() == "전체 계정 ▸"
        assert bar2.scroll.isVisible() is False
        bar2.toggle_accounts()
        qapp.processEvents()
        assert bar2.accounts_open is True
        assert bar2.scroll.isVisible() is True
    finally:
        bar2.close()
        qapp.processEvents()


def _make_answer_manager(tmp_path, monkeypatch):
    import chrome_profiles as cp
    import failure_watch as fw

    fw.reset()
    monkeypatch.setattr(cp, "data_dir", lambda _skill: tmp_path)
    mgr = cp.Manager.__new__(cp.Manager)
    cp.QMainWindow.__init__(mgr)
    mgr.cfg = {"group_prompts": {"개발": {"recommend": "A안 추천대로 진행"}}}
    mgr.group_of = lambda _key: "개발"
    mgr.profiles = {}
    mgr.worker_name = lambda _key: None
    mgr.windows = {
        101: {"key": "P1", "chat_url": "https://claude.ai/chat/1"},
        102: {"key": "P2", "chat_url": "https://claude.ai/chat/2"},
        103: {"key": "P3", "chat_url": "https://claude.ai/chat/3"},
    }
    mgr.replies = {
        101: {"chat": {"messages": [{"who": "Claude", "text": "첫 질문입니다. 추천합니다."}]}},
        102: {"chat": {"messages": [{"who": "Claude", "text": "둘째 질문입니다."}]}},
        103: {"chat": {"messages": [{"who": "Claude", "text": "셋째 질문입니다."}]}},
    }
    mgr._state = {
        "groups": [
            {
                "name": "개발",
                "cards": [
                    {"key": "P1", "name": "161", "open": True, "hwnd": 101, "kind": "ask", "chat_url": "https://claude.ai/chat/1", "ask_text": "첫 질문"},
                    {"key": "P2", "name": "162", "open": True, "hwnd": 102, "kind": "ask", "chat_url": "https://claude.ai/chat/2", "ask_text": "둘째 질문"},
                    {"key": "P3", "name": "163", "open": True, "hwnd": 103, "kind": "ask", "chat_url": "https://claude.ai/chat/3", "ask_text": "셋째 질문"},
                ],
            }
        ],
        "todo": [],
    }
    mgr.recent_dashboard_state = lambda: mgr._state
    mgr.dashboard_state = lambda: mgr._state
    mgr.side_bar = None
    mgr._init_answer_flow()
    return cp, fw, mgr


def test_queue_sends_three_after_idle(qapp, tmp_path, monkeypatch):
    cp, fw, mgr = _make_answer_manager(tmp_path, monkeypatch)
    sent = []
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text, kw.get("cooldown"))))
    mgr.reply_from_dashboard = lambda h, t, u, **kw: (sent.append((h, t, u)), setattr(mgr, "_last_reply_logged", True), True)[2]
    try:
        assert mgr._enqueue_answer({"url": "https://claude.ai/chat/1", "hwnd": 101, "key": "P1", "name": "161", "reply_text": "첫 질문입니다. 추천합니다."}, "답1", now=100.0)
        assert mgr._enqueue_answer({"url": "https://claude.ai/chat/2", "hwnd": 102, "key": "P2", "name": "162", "reply_text": "둘째 질문입니다."}, "답2", now=101.0)
        assert mgr._enqueue_answer({"url": "https://claude.ai/chat/3", "hwnd": 103, "key": "P3", "name": "163", "reply_text": "셋째 질문입니다."}, "답3", now=102.0)
        assert mgr.send_queue_timer.isActive() is True

        # 유휴 3초 미만이면 안 보냄
        mgr._pump_send_queue(now=105.0, idle_seconds=2.0)
        assert sent == []

        # 유휴 3초 이상이면 한 틱에 하나씩 순서대로 전송
        mgr._pump_send_queue(now=106.0, idle_seconds=3.0)
        mgr._pump_send_queue(now=107.0, idle_seconds=3.0)
        mgr._pump_send_queue(now=108.0, idle_seconds=3.0)

        assert sent == [
            (101, "답1", "https://claude.ai/chat/1"),
            (102, "답2", "https://claude.ai/chat/2"),
            (103, "답3", "https://claude.ai/chat/3"),
        ]
        assert signals == [
            (184, "띠에서 답 보냄: 161 누른 뒤 6초", 0),
            (184, "띠에서 답 보냄: 162 누른 뒤 6초", 0),
            (184, "띠에서 답 보냄: 163 누른 뒤 6초", 0),
        ]
        assert mgr.send_queue.waiting_urls() == []
        assert mgr.send_queue_timer.isActive() is False
    finally:
        mgr.send_queue_timer.stop()
        if mgr.answer_card is not None:
            mgr.answer_card.close()
        fw.reset()


def test_failed_text_comes_back(qapp, tmp_path, monkeypatch):
    cp, fw, mgr = _make_answer_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: fw.note(title, lines, now=120.0))
    mgr.label = lambda hwnd: "161"
    mgr.set_work_chat = lambda hwnd: None
    mgr.mark_chat_active_for_title = lambda url, hwnd: None
    mgr.dashboard_note = lambda hwnd, msg: None
    monkeypatch.setattr(cp, "run_in_claude_tab", lambda hwnd, go: (False, "입력칸에 못 넣음"))
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 0)
    monkeypatch.setattr(cp, "get_clipboard", lambda: None)
    monkeypatch.setattr(cp, "set_clipboard", lambda text: None)
    monkeypatch.setattr(cp, "keep_foreground", lambda hwnd: None)
    monkeypatch.setattr(cp.time, "sleep", lambda _s: None)
    try:
        assert mgr._enqueue_answer({"url": "https://claude.ai/chat/1", "hwnd": 101, "key": "P1", "name": "161", "reply_text": "첫 질문입니다. 추천합니다."}, "중요한 답장 글", now=100.0)
        # 두 번 실패 → failed 로 옮겨지고 failure_watch 에 중복 없이 1번만 기록
        mgr._pump_send_queue(now=110.0, idle_seconds=5.0)
        mgr._pump_send_queue(now=111.0, idle_seconds=5.0)
        assert mgr.send_queue.waiting_urls() == []
        active = fw.active(120.0)
        assert len(active) == 1
        assert active[0]["feature"] == "답 보내기"
        assert active[0]["count"] == 1
        assert active[0]["names"] == ["161"]

        # 그 물음의 카드를 다시 열면 쓰던 글이 입력칸에 채워짐
        mgr.open_answer_card("https://claude.ai/chat/1")
        qapp.processEvents()
        assert mgr.answer_card.isVisible() is True
        assert mgr.answer_card.input_edit.toPlainText() == "중요한 답장 글"
    finally:
        mgr.send_queue_timer.stop()
        if mgr.answer_card is not None:
            mgr.answer_card.close()
        fw.reset()


def test_queue_skips_when_question_changed(qapp, tmp_path, monkeypatch):
    cp, fw, mgr = _make_answer_manager(tmp_path, monkeypatch)
    called = []
    mgr.reply_from_dashboard = lambda h, t, u, **kw: called.append((h, t, u)) or True
    try:
        # 1) 마지막 답(물음)이 바뀜 → 보내지 않고 바로 failed(까닭: 물음이 바뀜), 글 보존
        assert mgr._enqueue_answer({"url": "https://claude.ai/chat/1", "hwnd": 101, "key": "P1", "name": "161", "reply_text": "첫 질문입니다. 추천합니다."}, "응", now=100.0)
        mgr.replies[101]["chat"]["messages"][-1]["text"] = "파일을 삭제할까요?"
        mgr._pump_send_queue(now=110.0, idle_seconds=5.0)
        assert called == []
        assert mgr.send_queue.waiting_urls() == []
        saved = mgr.send_queue.take_failed("https://claude.ai/chat/1")
        assert saved is not None and saved.text == "응" and saved.why == "물음이 바뀜"
        assert any(x["feature"] == "답 보내기" and x["names"] == ["161"] for x in fw.active())

        # 2) 카드가 이미 ask 가 아님(직접 답함) → 보내지 않고 바로 failed, 글 보존
        fw.reset()
        assert mgr._enqueue_answer({"url": "https://claude.ai/chat/2", "hwnd": 102, "key": "P2", "name": "162", "reply_text": "둘째 질문입니다."}, "확인", now=100.0)
        mgr._state["groups"][0]["cards"][1]["kind"] = "run"
        mgr._pump_send_queue(now=110.0, idle_seconds=5.0)
        assert called == []
        saved2 = mgr.send_queue.take_failed("https://claude.ai/chat/2")
        assert saved2 is not None and saved2.text == "확인" and saved2.why == "물음이 바뀜"
    finally:
        mgr.send_queue_timer.stop()
        if mgr.answer_card is not None:
            mgr.answer_card.close()
        fw.reset()


def test_streaming_retry_not_shown_as_failure(qapp, tmp_path, monkeypatch):
    cp, fw, mgr = _make_answer_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: fw.note(title, lines, now=120.0))
    mgr.label = lambda hwnd: "161"
    mgr.set_work_chat = lambda hwnd: None
    mgr.mark_chat_active_for_title = lambda url, hwnd: None
    mgr.dashboard_note = lambda hwnd, msg: None
    monkeypatch.setattr(cp, "run_in_claude_tab", lambda hwnd, go: (False, "답하는 중"))
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 0)
    monkeypatch.setattr(cp, "get_clipboard", lambda: None)
    monkeypatch.setattr(cp, "set_clipboard", lambda text: None)
    monkeypatch.setattr(cp, "keep_foreground", lambda hwnd: None)
    monkeypatch.setattr(cp.time, "sleep", lambda _s: None)
    try:
        assert mgr._enqueue_answer({"url": "https://claude.ai/chat/1", "hwnd": 101, "key": "P1", "name": "161", "reply_text": "첫 질문입니다. 추천합니다."}, "이어가", now=100.0)
        mgr._pump_send_queue(now=110.0, idle_seconds=5.0)
        # 30초 뒤 재시도 대상은 failure_watch 에 뜨지 않고 대기열에 남는다
        assert fw.active(120.0) == []
        assert mgr.send_queue.waiting_urls() == ["https://claude.ai/chat/1"]
        # 30초 전에는 다시 시도하지 않음
        assert mgr.send_queue.next_ready(now=139.0, idle_seconds=5.0, composing=False) is None
        # 30초 지나면 다시 꺼내짐
        retry = mgr.send_queue.next_ready(now=141.0, idle_seconds=5.0, composing=False)
        assert retry is not None and retry.url == "https://claude.ai/chat/1" and retry.attempts == 0
    finally:
        mgr.send_queue_timer.stop()
        if mgr.answer_card is not None:
            mgr.answer_card.close()
        fw.reset()


def test_queue_restored_only_if_still_asking(qapp, tmp_path, monkeypatch):
    cp, fw, mgr1 = _make_answer_manager(tmp_path, monkeypatch)
    queue_file = tmp_path / "send_queue.json"
    try:
        assert mgr1._enqueue_answer(
            {"url": "https://claude.ai/chat/1", "hwnd": 101, "key": "P1", "name": "161", "reply_text": "첫 질문입니다. 추천합니다."},
            "아직 묻는 중 답",
            now=100.0,
        )
        assert mgr1._enqueue_answer(
            {"url": "https://claude.ai/chat/2", "hwnd": 102, "key": "P2", "name": "162", "reply_text": "둘째 질문입니다."},
            "이미 답한 글",
            now=101.0,
        )
        assert mgr1._enqueue_answer(
            {"url": "https://claude.ai/chat/3", "hwnd": 103, "key": "P3", "name": "163", "reply_text": "셋째 질문입니다."},
            "아직 안 열린 창 답",
            now=102.0,
        )
        # auto_restart 경로에서도 send_queue.json 을 저장한다
        monkeypatch.setattr(cp.subprocess, "Popen", lambda *a, **kw: None)
        monkeypatch.setattr(mgr1, "close", lambda: None)
        monkeypatch.setattr(cp.QApplication, "quit", lambda: None)
        monkeypatch.setattr(cp, "automation_log", lambda *a, **kw: None)
        mgr1._code_changed = []
        mgr1.auto_restart()
        assert queue_file.exists()
    finally:
        mgr1.send_queue_timer.stop()
        if mgr1.answer_card is not None:
            mgr1.answer_card.close()

    # 다시 켜짐: 읽은 뒤 send_queue.json 은 지운다
    mgr2 = cp.Manager.__new__(cp.Manager)
    cp.QMainWindow.__init__(mgr2)
    mgr2.cfg = {"group_prompts": {}}
    mgr2.windows = {
        101: {"key": "P1", "chat_url": "https://claude.ai/chat/1"},
        102: {"key": "P2", "chat_url": "https://claude.ai/chat/2"},
        # 103 은 아직 안 열림
    }
    mgr2.replies = {
        101: {"chat": {"messages": [{"who": "Claude", "text": "첫 질문입니다. 추천합니다."}]}},
        102: {"chat": {"messages": [{"who": "Claude", "text": "둘째 질문입니다."}]}},
    }
    mgr2._state = {
        "groups": [
            {
                "name": "개발",
                "cards": [
                    {"key": "P1", "name": "161", "open": True, "hwnd": 101, "kind": "ask", "chat_url": "https://claude.ai/chat/1"},
                    {"key": "P2", "name": "162", "open": True, "hwnd": 102, "kind": "done", "chat_url": "https://claude.ai/chat/2"},
                    {"key": "P3", "name": "163", "open": False, "hwnd": 0, "kind": "ask", "chat_url": "https://claude.ai/chat/3"},
                ],
            }
        ],
        "todo": [],
    }
    mgr2.recent_dashboard_state = lambda: mgr2._state
    mgr2.dashboard_state = lambda: mgr2._state
    mgr2.side_bar = None
    sent = []
    monkeypatch.setattr(cp, "confirm_signal", lambda *a, **kw: None)
    mgr2.reply_from_dashboard = lambda h, t, u, **kw: (sent.append((h, t, u)), setattr(mgr2, "_last_reply_logged", True), True)[2]
    try:
        mgr2._init_answer_flow(now=120.0)
        assert not queue_file.exists()
        assert mgr2.send_queue.waiting_urls() == [
            "https://claude.ai/chat/1",
            "https://claude.ai/chat/2",
            "https://claude.ai/chat/3",
        ]

        # 1) chat/1 만 같은 주소·열림·kind=='ask' 이라 전송됨, chat/2(done) 는 안 보냄, chat/3(미열림) 는 아직 대기
        mgr2._pump_send_queue(now=125.0, idle_seconds=5.0)
        assert sent == [(101, "아직 묻는 중 답", "https://claude.ai/chat/1")]
        assert mgr2.send_queue.waiting_urls() == ["https://claude.ai/chat/3"]
        failed2 = mgr2.send_queue.take_failed("https://claude.ai/chat/2")
        assert failed2 is not None and failed2.why == "물음이 바뀜"
    finally:
        mgr2.send_queue_timer.stop()
        if mgr2.answer_card is not None:
            mgr2.answer_card.close()
        fw.reset()


def test_queue_restore_timeout_keeps_text(qapp, tmp_path, monkeypatch):
    cp, fw, mgr1 = _make_answer_manager(tmp_path, monkeypatch)
    queue_file = tmp_path / "send_queue.json"
    try:
        assert mgr1._enqueue_answer(
            {"url": "https://claude.ai/chat/1", "hwnd": 101, "key": "P1", "name": "161", "reply_text": "첫 질문입니다. 추천합니다."},
            "꼭 남겨야 할 답",
            now=1000.0,
        )
        mgr1._save_send_queue()
        assert queue_file.exists()
    finally:
        mgr1.send_queue_timer.stop()

    mgr2 = cp.Manager.__new__(cp.Manager)
    cp.QMainWindow.__init__(mgr2)
    mgr2.cfg = {"group_prompts": {}}
    mgr2.group_of = lambda _key: "개발"
    mgr2.worker_name = lambda _key: None
    mgr2.profiles = {}
    mgr2.windows = {}
    mgr2.replies = {}
    mgr2._state = {"groups": [{"name": "개발", "cards": []}], "todo": []}
    mgr2.recent_dashboard_state = lambda: mgr2._state
    mgr2.dashboard_state = lambda: mgr2._state
    mgr2.side_bar = None
    sent = []
    mgr2.reply_from_dashboard = lambda h, t, u, **kw: sent.append((h, t, u)) or True
    try:
        mgr2._init_answer_flow(now=1000.0)
        assert not queue_file.exists()
        assert mgr2.send_queue.waiting_urls() == ["https://claude.ai/chat/1"]

        # 89초: 아직 확인 대기(실패·전송 안 함)
        mgr2._pump_send_queue(now=1089.0, idle_seconds=5.0)
        assert sent == []
        assert mgr2.send_queue.waiting_urls() == ["https://claude.ai/chat/1"]

        # 90초: 확인되지 않아 failed 로 옮기고 글 보존
        mgr2._pump_send_queue(now=1090.0, idle_seconds=5.0)
        assert sent == []
        assert mgr2.send_queue.waiting_urls() == []
        assert mgr2.send_queue_timer.isActive() is False
        assert any(x["feature"] == "답 보내기" and x["names"] == ["161"] for x in fw.active())

        # 나중에 같은 물음 창이 열리면 잃지 않은 글이 답 카드에 되살아남
        mgr2.windows = {101: {"key": "P1", "chat_url": "https://claude.ai/chat/1"}}
        mgr2.replies = {101: {"chat": {"messages": [{"who": "Claude", "text": "첫 질문입니다. 추천합니다."}]}}}
        mgr2._state = {
            "groups": [{
                "name": "개발",
                "cards": [{
                    "key": "P1", "name": "161", "open": True, "hwnd": 101,
                    "kind": "ask", "chat_url": "https://claude.ai/chat/1",
                }],
            }],
            "todo": [],
        }
        mgr2.open_answer_card("https://claude.ai/chat/1")
        qapp.processEvents()
        assert mgr2.answer_card.isVisible() is True
        assert mgr2.answer_card.input_edit.toPlainText() == "꼭 남겨야 할 답"
    finally:
        mgr2.send_queue_timer.stop()
        if mgr2.answer_card is not None:
            mgr2.answer_card.close()
        fw.reset()


def test_unsure_send_is_not_repeated_and_sent_question_hides(qapp, tmp_path, monkeypatch):
    """글이 이미 들어갔을 수 있는 실패는 다시 보내지 않고, 보낸 물음은 잠깐 숨긴다(ISSUE-184 총괄 검토)."""
    cp, fw, mgr = _make_answer_manager(tmp_path, monkeypatch)
    url = "https://claude.ai/chat/1"
    item = {"url": url, "hwnd": 101, "key": "P1", "name": "161", "reply_text": "첫 질문입니다. 추천합니다."}
    calls = []

    def reply(err):
        def fn(hwnd, text, u, **kw):
            calls.append(text)
            mgr._last_reply_error = err
            return not err
        return fn
    try:
        mgr.reply_from_dashboard = reply("입력칸에 못 넣음")
        assert mgr._enqueue_answer(item, "응", now=100.0)
        mgr._pump_send_queue(now=110.0, idle_seconds=5.0)
        mgr._pump_send_queue(now=111.0, idle_seconds=5.0)
        assert calls == ["응"] and mgr.send_queue.waiting_urls() == []
        assert mgr.send_queue.take_failed(url).text == "응"

        mgr.reply_from_dashboard = reply("창을 앞으로 가져오지 못함")   # 넣기 전에 멈춘 것은 다시 한다
        assert mgr._enqueue_answer(item, "네", now=200.0)
        mgr._pump_send_queue(now=210.0, idle_seconds=5.0)
        assert mgr.send_queue.waiting_urls() == [url]
        mgr.reply_from_dashboard = reply("")
        mgr._pump_send_queue(now=211.0, idle_seconds=5.0)
        assert calls == ["응", "네", "네"]
        assert mgr.ask_snoozed[url] == 271.0
    finally:
        mgr.send_queue_timer.stop()
        fw.reset()


def test_row_without_url_opens_window_not_other_card(qapp, tmp_path, monkeypatch):
    cp, fw, mgr = _make_answer_manager(tmp_path, monkeypatch)
    try:
        assert mgr._build_answer_item("") is None
        assert mgr._build_answer_item(None) is not None
    finally:
        mgr.send_queue_timer.stop()
        fw.reset()


def test_sidebar_todo_rows_limit_and_open_card(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)
    from PySide6.QtWidgets import QLabel, QPushButton

    opened = []

    class FakeManager:
        def __init__(self):
            self.cfg = {
                "todo_items": {
                    "t1": {"text": "알림장 색 점검", "group": "홈페이지", "state": "todo"},
                    "t2": {"text": "끝난 항목은 빼기", "group": "홈페이지", "state": "done"},
                    "t3": {"text": "급식표 정렬", "group": "홈페이지", "state": "todo"},
                }
            }
            self._unassigned_tasks_cache = [
                {"group": "my-skills", "no": "T10", "title": "스킬 정리"},
                {"group": "my-skills", "no": "T11", "title": "문서 다듬기"},
                {"group": "my-skills", "no": "T12", "title": "보이면 안 됨"},
            ]
            self._assign_queue = [
                {"who": "182", "title": "알림장 글꼴", "group": "홈페이지"},
            ]

        def screen(self):
            return qapp.primaryScreen()

        def dashboard_state(self):
            return {"groups": [], "todo": []}

        def side_bar_activate(self, item):
            pass

        def open_dashboard(self):
            pass

        def cached_unassigned_tasks(self):
            return list(self._unassigned_tasks_cache)

        def open_assign_card(self, prefill=""):
            opened.append(prefill)

    bar = SideBar(FakeManager())
    try:
        bar.show()
        qapp.processEvents()

        # '+ 시킬 일' 영역은 답할 것(ask_box) 바로 아래
        assert bar.layout.indexOf(bar.assign_box) == bar.layout.indexOf(bar.ask_box) + 1

        widgets = [bar.assign_layout.itemAt(i).widget() for i in range(bar.assign_layout.count())]
        buttons = [w for w in widgets if isinstance(w, QPushButton)]
        labels = [w for w in widgets if isinstance(w, QLabel)]

        # 보내는 중 줄
        assert [lbl.text() for lbl in labels] == ["→ 182 알림장 글꼴 (보내는 중)"]

        # '+ 시킬 일' + 줄 일 최대 3줄 (todo_items 2개 먼저 + 안 잡은 일 1개)
        assert buttons[0].text() == "+ 시킬 일"
        todo_btns = buttons[1:]
        assert len(todo_btns) == 3
        assert "알림장 색 점검" in todo_btns[0].text()
        assert "급식표 정렬" in todo_btns[1].text()
        assert "T10 스킬 정리" in todo_btns[2].text()

        # 누르면 글이 채워진 채 카드 열기 요청
        buttons[0].click()
        todo_btns[0].click()
        todo_btns[2].click()
        assert opened == [
            "",
            "홈페이지 알림장 색 점검",
            "my-skills T10 스킬 정리",
        ]

        # 접힌 띠에서는 '+' 하나만
        bar.toggle_width()
        qapp.processEvents()
        c_widgets = [bar.assign_layout.itemAt(i).widget() for i in range(bar.assign_layout.count())]
        assert len(c_widgets) == 1
        assert isinstance(c_widgets[0], QPushButton)
        assert c_widgets[0].text() == "+"
    finally:
        bar.close()
        qapp.processEvents()


def test_sidebar_refresh_never_computes_tasks(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)
    import chrome_profiles as cp
    import work_board as wb

    def boom(*a, **kw):
        raise AssertionError("띠 갱신에서 task_tab_rows 를 부르면 안 됩니다")

    monkeypatch.setattr(wb, "task_tab_rows", boom)

    class FakeManager:
        def __init__(self):
            self.cfg = {"todo_items": {}}
            self.cache_calls = 0

        def screen(self):
            return qapp.primaryScreen()

        def dashboard_state(self):
            return {"groups": [], "todo": []}

        def side_bar_activate(self, item):
            pass

        def open_dashboard(self):
            pass

        def cached_unassigned_tasks(self):
            self.cache_calls += 1
            return [{"group": "my-skills", "no": "T99", "title": "미리 셈한 일"}]

    mgr = FakeManager()
    bar = SideBar(mgr)
    try:
        bar.show()
        bar.refresh()
        bar.refresh()
        bar.toggle_width()
        bar.refresh()
        qapp.processEvents()
        assert mgr.cache_calls >= 3
    finally:
        bar.close()
        qapp.processEvents()

    # 매니저의 배경 갱신 함수는 run_in_background 를 통해서만 task_tab_rows 를 부른다
    bg_jobs = []
    monkeypatch.setattr(cp, "run_in_background", lambda fn: bg_jobs.append(fn))
    monkeypatch.setattr(wb, "task_tab_rows", lambda g, todos, hist, now=None: {
        "open": [
            {"unassigned": True, "no": "T5", "title": "안 잡은 일", "assign_key": "T5", "assign_title": "안 잡은 일"},
            {"unassigned": False, "no": "T6", "title": "이미 잡은 일"},
        ]
    })
    mgr2 = cp.Manager.__new__(cp.Manager)
    mgr2._unassigned_tasks_cache = []
    mgr2._unassigned_tasks_refreshing = False
    mgr2.recent_dashboard_state = lambda: {
        "groups": [{"name": "홈페이지", "cards": []}],
        "todos": [],
        "task_history": [],
    }
    assert mgr2.start_unassigned_tasks_refresh() is True
    assert mgr2.cached_unassigned_tasks() == []
    assert len(bg_jobs) == 1
    bg_jobs[0]()
    assert mgr2.cached_unassigned_tasks() == [
        {"group": "홈페이지", "no": "T5", "title": "안 잡은 일", "assign_key": "T5", "assign_title": "안 잡은 일"}
    ]


def test_line_up_count_shown(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)
    long_text = "가나다라마바사아자차카타파하" * 4   # 56자 → 말풍선에는 앞 40자만

    class FakeManager:
        def __init__(self):
            self.queues = {
                "P1": [
                    {"tid": "t1", "no": 1, "text": long_text},
                    {"tid": "t2", "no": 2, "text": "둘째 일"},
                ],
                "P2": [],
            }
            self._state = {
                "groups": [{
                    "name": "개발",
                    "cards": [
                        {"key": "P1", "name": "161", "open": True, "kind": "run", "chat_title": "작업 중"},
                        {"key": "P2", "name": "162", "open": True, "kind": "idle", "chat_title": "빈 창"},
                    ],
                }],
                "todo": [],
            }

        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self): return self._state
        def side_bar_activate(self, item): pass
        def open_dashboard(self): pass
        def line_up_rows(self, key): return list(self.queues.get(key, []))

    mgr = FakeManager()
    bar = SideBar(mgr)
    try:
        bar.show()
        qapp.processEvents()
        cards = [w for w in _row_widgets(bar) if isinstance(w, CardRow)]
        assert [c.card_key for c in cards] == ["P1", "P2"]
        assert cards[0].queue_badge is not None
        assert cards[0].queue_badge.text() == "+2"
        assert cards[1].queue_badge is None
        tip = cards[0].toolTip()
        assert f"1. {long_text[:40]}" in tip
        assert long_text[:41] not in tip
        assert "2. 둘째 일" in tip

        # 서명이 같으면 다시 그리지 않는다
        first_p1, first_p2 = cards[0], cards[1]
        bar.refresh()
        qapp.processEvents()
        cards_same = [w for w in _row_widgets(bar) if isinstance(w, CardRow)]
        assert cards_same[0] is first_p1 and cards_same[1] is first_p2

        # 글 내용이 바뀌면 서명이 달라져 다시 그린다
        mgr.queues["P1"][1]["text"] = "둘째 일 수정"
        bar.refresh()
        qapp.processEvents()
        cards_changed = [w for w in _row_widgets(bar) if isinstance(w, CardRow)]
        assert cards_changed[0] is not first_p1
        assert "2. 둘째 일 수정" in cards_changed[0].toolTip()

        # 0개가 되면 표시가 사라진다
        mgr.queues["P1"] = []
        bar.refresh()
        qapp.processEvents()
        cards_empty = [w for w in _row_widgets(bar) if isinstance(w, CardRow)]
        assert cards_empty[0].queue_badge is None
        assert "다음 차례" not in cards_empty[0].toolTip()
    finally:
        bar.close()
        qapp.processEvents()


def test_line_up_menu_remove_and_move(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QMenu
    import chrome_profiles as cp
    import line_up

    mgr = cp.Manager.__new__(cp.Manager)
    cp.QMainWindow.__init__(mgr)
    todos = {}
    t1 = line_up.add(todos, "sid:P1", "첫째 차례 일", "개발")["tid"]
    t2 = line_up.add(todos, "sid:P1", "둘째 차례 일", "개발")["tid"]
    line_up.add(todos, "sid:P3", "가득 1", "개발")
    line_up.add(todos, "sid:P3", "가득 2", "개발")
    line_up.add(todos, "sid:P3", "가득 3", "개발")

    mgr.cfg = {"todo_items": todos}
    mgr.save_calls = 0
    mgr.save = lambda: setattr(mgr, "save_calls", mgr.save_calls + 1)
    mgr.sid = lambda key: f"sid:{key}" if key else ""
    mgr.dashboard_state = lambda: {
        "groups": [
            {
                "name": "개발",
                "cards": [
                    {"key": "P1", "name": "161", "open": True, "kind": "run"},
                    {"key": "P2", "name": "162", "open": True, "kind": "idle"},
                    {"key": "P3", "name": "163", "open": True, "kind": "idle"},
                ],
            },
            {
                "name": "다른그룹",
                "cards": [
                    {"key": "P4", "name": "164", "open": True, "kind": "idle"},
                ],
            },
        ],
        "todo": [],
    }
    mgr.side_bar_activate = lambda item: None
    mgr.side_bar_icon = lambda key: None
    mgr.open_dashboard = lambda: None

    # 빈 키·없는 tid 방어
    assert mgr.line_up_rows("") == []
    assert mgr.line_up_remove("") is False
    assert mgr.line_up_move("", "P2")["ok"] is False
    assert mgr.line_up_move(t1, "")["ok"] is False

    bar = SideBar(mgr)
    mgr.side_bar = bar
    try:
        bar.show()
        qapp.processEvents()
        cards = [w for w in _row_widgets(bar) if isinstance(w, CardRow)]
        p1_row, p2_row = cards[0], cards[1]
        assert p1_row.queue_badge.text() == "+2"
        assert p2_row.queue_badge is None

        # 차례 없는 P2 에는 '차례 보기·빼기' 메뉴가 없음(오른쪽 클릭 메뉴 자체도 안 열림)
        opened_menus = []
        action_plan = []

        class FakeMenu(QMenu):
            def exec(self_menu, *_args):
                top_names = [a.text() for a in self_menu.actions() if not a.isSeparator()]
                opened_menus.append((top_names, self_menu))
                if action_plan:
                    fn = action_plan.pop(0)
                    fn(self_menu)
                return None

        monkeypatch.setattr(side_bar, "QMenu", FakeMenu)
        p2_row.customContextMenuRequested.emit(QPoint(4, 4))
        assert len(opened_menus) == 1
        assert "차례 보기·빼기" not in opened_menus[0][0]

        # P1 오른쪽 클릭 → 차례 보기·빼기 → 첫째 일 '빼기' → 적어 둔 일로 남고 저장·새로 고침
        captured_peers = []

        def _pick_remove(menu):
            q_menu = next(a.menu() for a in menu.actions() if a.text() == "차례 보기·빼기")
            item_menu = q_menu.actions()[0].menu()
            move_menu = next(a.menu() for a in item_menu.actions() if a.text() == "다른 계정으로")
            captured_peers.extend(a.text() for a in move_menu.actions())
            remove_act = next(a for a in item_menu.actions() if a.text() == "빼기")
            remove_act.trigger()

        action_plan.append(_pick_remove)
        p1_row.customContextMenuRequested.emit(QPoint(4, 4))
        qapp.processEvents()

        # 같은 그룹의 다른 계정만 표시(자기 자신 P1, 다른 그룹 P4 제외)
        assert captured_peers == ["162", "163"]
        assert todos[t1]["state"] == "todo"
        assert "queue_sid" not in todos[t1] and "queue_no" not in todos[t1]
        assert mgr.save_calls == 1
        cards = [w for w in _row_widgets(bar) if isinstance(w, CardRow)]
        assert cards[0].queue_badge.text() == "+1"

        # 꽉 찬 계정(P3, 3개)으로 옮기기 → 거절, 상태 줄에 까닭, 저장 안 됨, P1 에 그대로 남음
        def _pick_move_p3(menu):
            q_menu = next(a.menu() for a in menu.actions() if a.text() == "차례 보기·빼기")
            item_menu = q_menu.actions()[0].menu()
            move_menu = next(a.menu() for a in item_menu.actions() if a.text() == "다른 계정으로")
            next(a for a in move_menu.actions() if a.text() == "163").trigger()

        action_plan.append(_pick_move_p3)
        cards[0].customContextMenuRequested.emit(QPoint(4, 4))
        qapp.processEvents()
        assert "3개까지" in mgr.statusBar().currentMessage()
        assert mgr.save_calls == 1
        assert todos[t2]["queue_sid"] == "sid:P1"

        # 빈 계정(P2)으로 옮기기 → 성공, 저장·띠 새로 고침
        def _pick_move_p2(menu):
            q_menu = next(a.menu() for a in menu.actions() if a.text() == "차례 보기·빼기")
            item_menu = q_menu.actions()[0].menu()
            move_menu = next(a.menu() for a in item_menu.actions() if a.text() == "다른 계정으로")
            next(a for a in move_menu.actions() if a.text() == "162").trigger()

        action_plan.append(_pick_move_p2)
        cards = [w for w in _row_widgets(bar) if isinstance(w, CardRow)]
        cards[0].customContextMenuRequested.emit(QPoint(4, 4))
        qapp.processEvents()
        assert mgr.save_calls == 2
        assert todos[t2]["queue_sid"] == "sid:P2"
        cards = [w for w in _row_widgets(bar) if isinstance(w, CardRow)]
        assert cards[0].queue_badge is None
        assert cards[1].queue_badge.text() == "+1"
    finally:
        bar.close()
        qapp.processEvents()


def test_line_up_paused_color(qapp, tmp_path, monkeypatch):
    _isolated_settings(monkeypatch, tmp_path)

    class FakeManager:
        def __init__(self):
            self.queues = {
                "P1": [
                    {"tid": "t1", "no": 1, "text": "첫째 일"},
                    {"tid": "t2", "no": 2, "text": "둘째 일"},
                ],
                "P2": [
                    {"tid": "t3", "no": 1, "text": "경고 계정 일"},
                ],
            }
            self._state = {
                "groups": [{
                    "name": "개발",
                    "cards": [
                        {"key": "P1", "name": "161", "open": True, "kind": "run", "chat_title": "작업"},
                        {"key": "P2", "name": "162", "open": True, "kind": "idle", "pause": "⚠ 90% 사용 · 12:00 초기화", "chat_title": "경고"},
                    ],
                }],
                "todo": [],
            }

        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self): return self._state
        def side_bar_activate(self, item): pass
        def open_dashboard(self): pass
        def line_up_rows(self, key): return list(self.queues.get(key, []))

    mgr = FakeManager()
    bar = SideBar(mgr)
    try:
        bar.show()
        qapp.processEvents()
        cards = [w for w in _row_widgets(bar) if isinstance(w, CardRow)]
        p1_before = cards[0]
        assert p1_before.queue_badge.text() == "+2"
        assert "#9ec5ff" in p1_before.queue_badge.styleSheet()
        assert "풀리면 이어서 보냄 · 오른쪽 클릭으로 옮기기" not in p1_before.toolTip()
        # '⚠ 90% 사용' 경고는 소진이 아님 → 주황 아님
        assert "#9ec5ff" in cards[1].queue_badge.styleSheet()
        assert "풀리면 이어서 보냄 · 오른쪽 클릭으로 옮기기" not in cards[1].toolTip()

        # P1 이 소진되면 차례는 그대로 두고 +2 가 주황(#e6a23c), 말풍선에 안내 줄 추가
        mgr._state["groups"][0]["cards"][0]["kind"] = "stopped"
        mgr._state["groups"][0]["cards"][0]["pause"] = "⏸ 12:30까지"
        bar.refresh()
        qapp.processEvents()
        cards = [w for w in _row_widgets(bar) if isinstance(w, CardRow)]
        p1_after = cards[0]
        assert p1_after is not p1_before
        assert p1_after.queue_badge.text() == "+2"
        assert "#e6a23c" in p1_after.queue_badge.styleSheet()
        assert "1. 첫째 일" in p1_after.toolTip()
        assert "2. 둘째 일" in p1_after.toolTip()
        assert "풀리면 이어서 보냄 · 오른쪽 클릭으로 옮기기" in p1_after.toolTip()
    finally:
        bar.close()
        qapp.processEvents()


def test_band_look_auto_and_chosen():
    assert side_bar.band_look(9) == (9, 240)              # 학교 PC: 그대로
    assert side_bar.band_look(13.5) == (11, 320)          # 윈도우 글자 150% PC
    assert side_bar.band_look(13.5, 14, 400) == (14, 400)
    assert side_bar.band_look(9, 99, 9999) == (side_bar.FONT_MAX, side_bar.WIDTH_MAX)
    assert side_bar.band_look(-1) == (9, 240)


def test_look_saved_on_this_pc_and_reset(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    _isolated_settings(monkeypatch, tmp_path)
    monkeypatch.setattr(side_bar, "QApplication", app)   # 글자 크기는 아래에서 정한 값으로
    monkeypatch.setattr(side_bar, "band_look", lambda _pt, f=0, w=0, _real=side_bar.band_look: _real(13.5, f, w))
    manager = type("M", (), {"recent_dashboard_state": lambda self: {"groups": []}})()
    bar = SideBar(manager)
    assert (bar.font_pt, bar.width()) == (11, 320)
    bar.change_look(font_step=1)
    bar.change_look(width_step=side_bar.WIDTH_STEP)
    assert (bar.font_pt, bar.width()) == (12, 360)
    bar.close()
    again = SideBar(manager)
    assert (again.font_pt, again.width()) == (12, 360)
    again.change_look()
    assert (again.font_pt, again.width()) == (11, 320)
    again.close()


def test_row_shows_window_open_or_closed():
    QApplication.instance() or QApplication([])
    info = card_line({"kind": "idle", "name": "174", "chat_title": "t25"})
    on, off = CardRow(info, None, lambda: None), CardRow(info, None, lambda: None, is_open=False)
    assert (on.window_mark.text(), off.window_mark.text()) == ("●", "○")
    assert on.toolTip().startswith("창 켜짐") and off.toolTip().startswith("창 꺼짐")


def test_todo_line_drops_date_note_only_in_line():
    row = side_bar.assign_todo_rows({}, {"a": {"text": "T175 (선생님 요청 2026-12-23) 우주 단원 카드"}})[0]
    assert row["text"] == "· T175 우주 단원 카드" and "2026-12-23" in row["tooltip"] and "2026-12-23" in row["prefill"]
    assert side_bar.short_todo("(2026-12-23)") == "(2026-12-23)"


def test_long_title_never_widens_row():
    QApplication.instance() or QApplication([])
    info = card_line({"kind": "idle", "name": "171", "chat_title": "아주 긴 제목 " * 10})
    row = CardRow(info, None, lambda: None)
    assert row.minimumSizeHint().width() < 180
    title = row.findChild(side_bar.ElidedLabel)
    title.resize(110, 20); title._fit()
    assert title.text().endswith("…") and title.full_text == info["task"]


def test_dialog_fronter_moves_hidden_dialog_next_to_band(qapp, tmp_path, monkeypatch):
    """뒤에 뜬 확인 창만, 새로 뜬 때 한 번만 띠 옆 맨 위로(ISSUE-196)."""
    from PySide6.QtWidgets import QMessageBox
    from side_bar import DialogFronter
    _isolated_settings(monkeypatch, tmp_path)

    class FakeManager:
        def __init__(self): self.signals = []
        def screen(self): return qapp.primaryScreen()
        def dashboard_state(self): return {"groups": [], "todo": []}
        def confirm_signal(self, issue, text): self.signals.append((issue, text))

    mgr = FakeManager()
    bar = SideBar(mgr)
    bar.dialog_fronter.timer.stop()
    box = QMessageBox()
    box.setWindowTitle("창 한 번에 닫기")
    now = {"dlg": None, "front": False}
    raised = []
    fronter = DialogFronter(bar, find=lambda: now["dlg"], is_front=lambda: now["front"], raise_window=raised.append)
    fronter.timer.stop()
    try:
        assert fronter.check() is False
        box.show()
        qapp.processEvents()
        now["dlg"] = box
        assert fronter.check() is True
        assert raised == [int(box.winId())]
        assert qapp.primaryScreen().availableGeometry().contains(box.frameGeometry().center())
        assert [i for i, _t in mgr.signals].count(196) == 1
        assert fronter.check() is False          # 옮긴 뒤 선생님이 끌어다 놓아도 다시 안 건드림
        now["dlg"] = None
        fronter.check()
        now.update(dlg=box, front=True)          # 이미 앞에 있으면 그대로
        assert fronter.check() is False
        assert len(raised) == 1
    finally:
        box.close()
        bar.close()
        qapp.processEvents()


def test_issue146_card_line_does_not_repeat_the_number():
    card = {"worker": "claude-web-163", "name": "계정163", "kind": "work", "task_now": "T148", "task_now_label": "T148 받은노트 정리"}
    assert side_bar.card_line({**card, "chat_title": "T148 · 표 고치기"})["text"].count("T148") == 1
    assert "T148 받은노트 정리" in side_bar.card_line({**card, "chat_title": "T148"})["text"]
