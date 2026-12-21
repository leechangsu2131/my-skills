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


def test_edge_name_and_closed_title_and_pause_hour():
    """ISSUE-132: 엣지는 E(이름), 닫힌 계정도 작업 대화 제목, 멈춘 것은 시각만 작게 + 멈춘 대화 제목."""
    from side_bar import short_name, resume_hour
    assert short_name("Edge · 한멜") == "E(한멜)"
    assert short_name("Edge · 애플 학생") == "E(애플)"
    assert short_name("Edge (lee@x.kr)") == "E(lee)" and short_name("Edge") == "Edge"
    assert short_name("168 (a@b)") == "168"
    assert resume_hour("⏸ 11:10까지 (2시간 3분)") == "11시" and resume_hour("11:40 풀림") == "11시반"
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
