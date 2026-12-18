"""이어서 할 때 글자 입력 없이 단추만 누르기 (ISSUE-125). 가짜 UIA 트리로만 시험한다."""
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import chrome_profiles as cp  # noqa: E402
from test_chrome_profiles_ui import _make_manager  # noqa: E402


class FakeRect:
    def __init__(self, left: int, top: int, right: int, bottom: int):
        self.left = left
        self.top = top
        self.right = right
        self.bottom = bottom

    def width(self) -> int:
        return self.right - self.left

    def height(self) -> int:
        return self.bottom - self.top


class FakeNodeList:
    def __init__(self, items):
        self._items = list(items)
        self.Length = len(self._items)

    def GetElement(self, idx: int):
        return self._items[idx]


class FakeUiaNode:
    def __init__(self, control_type: str, *, name: str = "", aria_role: str = "",
                 aria_props: str = "", rect: FakeRect | None = None,
                 enabled: bool = True, offscreen: bool = False,
                 children: list["FakeUiaNode"] | None = None,
                 on_invoke=None, help_text: str = ""):
        self.ControlTypeName = control_type
        self.ControlType = control_type
        self.Name = name
        self.HelpText = help_text
        self.AriaRole = aria_role
        self.AriaProperties = aria_props
        self.BoundingRectangle = rect or FakeRect(0, 0, 100, 30)
        self.IsEnabled = enabled
        self.IsOffscreen = offscreen
        self.CurrentIsEnabled = enabled
        self.CurrentIsOffscreen = offscreen
        self.children = list(children or [])
        self.parent = None
        for ch in self.children:
            ch.parent = self
        self._on_invoke = on_invoke
        self.invoked = 0

    def GetParentControl(self):
        return self.parent

    def GetInvokePattern(self):
        node = self

        class _Invoke:
            def Invoke(self_inner):
                node.invoked += 1
                if node._on_invoke:
                    node._on_invoke(node)

        return _Invoke()

    def _walk(self):
        for ch in self.children:
            yield ch
            yield from ch._walk()

    def _match(self, cond) -> bool:
        kind = cond[0]
        if kind == "and":
            return all(self._match(c) for c in cond[1])
        if kind == "prop":
            prop, val = cond[1], cond[2]
            return getattr(self, prop, None) == val
        return False

    def FindAll(self, _scope: int, cond):
        return FakeNodeList([n for n in self._walk() if n._match(cond)])

    def FindFirst(self, _scope: int, cond):
        for n in self._walk():
            if n._match(cond):
                return n
        return None


def _fake_uia(doc_node: FakeUiaNode):
    root_win = FakeUiaNode("WindowControl", children=[doc_node])
    root_win.Element = root_win

    class _Control:
        @staticmethod
        def CreateControlFromElement(el):
            return el

    auto = SimpleNamespace(
        PropertyId=SimpleNamespace(
            ControlTypeProperty="ControlType",
            NameProperty="Name",
            AriaRoleProperty="AriaRole",
        ),
        ControlType=SimpleNamespace(
            DocumentControl="DocumentControl",
            ButtonControl="ButtonControl",
            EditControl="EditControl",
        ),
        Control=_Control,
        ControlFromHandle=lambda _hwnd: root_win,
    )

    class _Client:
        @staticmethod
        def CreatePropertyCondition(prop, val):
            return ("prop", prop, val)

        @staticmethod
        def CreateAndCondition(a, b):
            return ("and", (a, b))

    return auto, _Client()


def test_auto_click_once_clicks_last_message_button_and_skips_old_ones(monkeypatch):
    """(가) 마지막 메시지 아래 '다시 시도' 누름 (나) 대화 위쪽 옛 '계속' 및 입력칸 아래 단추는 안 누름."""
    old_continue = FakeUiaNode("ButtonControl", name="계속", rect=FakeRect(40, 160, 120, 190))
    old_article = FakeUiaNode("GroupControl", aria_role="article", rect=FakeRect(20, 50, 700, 150))
    # 마지막 메시지 하단 안쪽의 작은 ↻ '다시 시도' 단추와 입력칸 위쪽 'Retry'
    last_retry_ko = FakeUiaNode("ButtonControl", name="다시 시도", rect=FakeRect(40, 370, 80, 396))
    last_article = FakeUiaNode("GroupControl", aria_role="article", rect=FakeRect(20, 220, 700, 400),
                               children=[last_retry_ko])
    below_send = FakeUiaNode("ButtonControl", name="계속", rect=FakeRect(600, 560, 680, 590))
    chat_input = FakeUiaNode("EditControl", aria_props="multiline=true", rect=FakeRect(20, 500, 700, 555))
    sidebar_btn = FakeUiaNode("GroupControl", aria_role="navigation", rect=FakeRect(0, 0, 200, 700),
                              children=[FakeUiaNode("ButtonControl", name="계속", rect=FakeRect(10, 420, 90, 445))])
    doc = FakeUiaNode("DocumentControl", children=[
        sidebar_btn, old_article, old_continue, last_article, chat_input, below_send,
    ])
    monkeypatch.setattr(cp, "_uia", lambda: _fake_uia(doc))

    clicked = cp.auto_click_once(101, list(cp.AUTO_CLICK_DEFAULT))
    assert clicked == "다시 시도"
    assert last_retry_ko.invoked == 1
    assert old_continue.invoked == 0
    assert below_send.invoked == 0
    assert sidebar_btn.children[0].invoked == 0

    # 마지막 메시지 아래('article' bottom 바깥)에 'Retry' 단추가 있으면 그것도 누르고, 옛 '계속'은 여전히 무시
    last_retry_ko.IsEnabled = False
    after_msg_retry = FakeUiaNode("ButtonControl", name="Retry", rect=FakeRect(40, 415, 110, 445))
    doc.children.insert(4, after_msg_retry)
    after_msg_retry.parent = doc
    assert cp.auto_click_once(101, list(cp.AUTO_CLICK_DEFAULT)) == "Retry"
    assert after_msg_retry.invoked == 1
    assert old_continue.invoked == 0


def test_auto_click_once_permission_mode_allows_buttons_anywhere(monkeypatch):
    """권한 요청(skip_if_streaming=False)은 위치 제한 없이 누를 수 있다."""
    top_btn = FakeUiaNode("ButtonControl", name="한 번 허용", rect=FakeRect(50, 90, 140, 120))
    last_article = FakeUiaNode("GroupControl", aria_role="article", rect=FakeRect(20, 220, 700, 400))
    doc = FakeUiaNode("DocumentControl", children=[top_btn, last_article])
    monkeypatch.setattr(cp, "_uia", lambda: _fake_uia(doc))

    assert cp.auto_click_once(101, ["한 번 허용"], skip_if_streaming=False) == "한 번 허용"
    assert top_btn.invoked == 1


def test_continue_button_only_by_default_and_typing_when_enabled(qapp, tmp_path, monkeypatch):
    """(다) 단추 없으면 입력 함수가 안 불리고 로그·할 일(❓)·알림 (라) 설정을 켜면 예전 입력 길."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr.cfg["continue_by_typing"] is False
        assert mgr.continue_by_typing_box.isChecked() is False

        chat1 = "https://claude.ai/chat/12500000-0000-0000-0000-000000000001"
        mgr.windows = {901: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat1}}
        mgr.replies = {901: {"status": "보낸 뒤 대기", "chat": {"messages": [{"who": "나", "text": "진행해 줘"}]}}}

        old_continue = FakeUiaNode("ButtonControl", name="계속", rect=FakeRect(40, 120, 120, 150))
        last_article = FakeUiaNode("GroupControl", aria_role="article", rect=FakeRect(20, 240, 700, 400))
        chat_input = FakeUiaNode("EditControl", aria_props="multiline=true", rect=FakeRect(20, 500, 700, 560))
        doc = FakeUiaNode("DocumentControl", children=[old_continue, last_article, chat_input])
        monkeypatch.setattr(cp, "_uia", lambda: _fake_uia(doc))
        monkeypatch.setattr(cp, "page_url", lambda _h: chat1)
        monkeypatch.setattr(cp, "dismiss_popups", lambda _h: [])
        monkeypatch.setattr(cp, "activate", lambda _h: True)
        monkeypatch.setattr(cp, "get_clipboard", lambda: (_ for _ in ()).throw(AssertionError("클립보드를 건드리면 안 됨")))
        monkeypatch.setattr(cp, "find_input", lambda _h: (_ for _ in ()).throw(AssertionError("find_input 이 불리면 안 됨")))
        monkeypatch.setattr(cp, "type_and_send", lambda *_a: (_ for _ in ()).throw(AssertionError("type_and_send 가 불리면 안 됨")))

        logs, notes = [], []
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
        monkeypatch.setattr(mgr, "notify", lambda title, text: notes.append((title, text)))

        # (다) 위쪽 옛 단추만 있고 아래 단추는 없음 → 입력 안 하고 로그·할 일·알림
        mgr.continue_interrupted(901, send=True)
        assert old_continue.invoked == 0
        assert any("누를 단추 없음(입력 안 함)" in line for _t, lines in logs for line in lines)
        assert any("직접 이어서 필요" in text for _title, text in notes)

        state = mgr.dashboard_state()
        assert any("직접 이어서 필요" in row["text"] and row["text"].startswith("❓") for row in state["todo"])
        card = next(c for g in state["groups"] for c in g["cards"] if c["key"] == "Profile 1")
        assert card["kind"] == "ask" and "직접 이어서 필요" in card["kind_note"]

        # 답이 시작되면 ❓ '직접 이어서 필요'는 저절로 치워짐
        mgr.replies[901] = {"status": "답하는 중", "chat": {"streaming": True, "messages": [{"who": "나", "text": "진행해 줘"}]}}
        state2 = mgr.dashboard_state()
        assert not any("직접 이어서 필요" in row["text"] for row in state2["todo"])

        # (라) 설정 칸을 켜면 저장되고, 단추가 없을 때 예전 입력 길로 보냄
        mgr.continue_by_typing_box.setChecked(True)
        assert mgr.cfg["continue_by_typing"] is True
        saved = mgr.cfg_to_file()
        assert saved["continue_by_typing"] is True

        sent = []
        monkeypatch.setattr(cp, "get_clipboard", lambda: "prev")
        monkeypatch.setattr(cp, "set_clipboard", lambda _t: None)
        monkeypatch.setattr(cp, "find_input", lambda _h: ("input_ctrl", "입력칸"))
        monkeypatch.setattr(cp, "type_and_send", lambda h, ctrl, txt: sent.append((h, ctrl, txt)) or True)
        mgr.replies[901] = {"status": "보낸 뒤 대기", "chat": {"messages": [{"who": "나", "text": "진행해 줘"}]}}
        mgr.continue_interrupted(901, send=True)
        assert sent == [(901, "input_ctrl", "다음")]
    finally:
        mgr.close()


def test_continue_by_typing_box_ignores_wheel_without_focus(qapp, tmp_path, monkeypatch):
    """ISSUE-100: continue_by_typing_box 는 자동 처리 묶음 안에 있고 초점 없이 휠로 바뀌지 않는다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr.continue_by_typing_box.focusPolicy() == Qt.FocusPolicy.StrongFocus
        ev = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, -120),
                         Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                         Qt.ScrollPhase.NoScrollPhase, False)
        before = mgr.continue_by_typing_box.isChecked()
        qapp.sendEvent(mgr.continue_by_typing_box, ev)
        assert mgr.continue_by_typing_box.isChecked() == before
    finally:
        mgr.close()
