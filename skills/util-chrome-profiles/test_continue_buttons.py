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


def test_issue167_continue_buttons_use_whole_last_message_group_and_safe_names(monkeypatch):
    old = FakeUiaNode("ButtonControl", name="다시 시도", rect=FakeRect(30, 700, 100, 730))
    last_article = FakeUiaNode("GroupControl", aria_role="article", rect=FakeRect(20, 855, 700, 1198))
    regen = FakeUiaNode("ButtonControl", name="재시도", rect=FakeRect(40, 1060, 110, 1085))
    resume = FakeUiaNode("ButtonControl", name="계속", rect=FakeRect(40, 1090, 110, 1120))
    last_article.children = [regen, resume]
    regen.parent = resume.parent = last_article
    chat_input = FakeUiaNode("EditControl", aria_props="multiline=true", rect=FakeRect(20, 1284, 700, 1330))
    doc = FakeUiaNode("DocumentControl", children=[old, last_article, chat_input])
    monkeypatch.setattr(cp, "_uia", lambda: _fake_uia(doc))

    assert cp.auto_click_once(101, list(cp.AUTO_CLICK_DEFAULT)) == "계속"
    assert resume.invoked == 1 and regen.invoked == 0 and old.invoked == 0

    resume.IsEnabled = False
    assert cp.auto_click_once(101, list(cp.AUTO_CLICK_DEFAULT)) is None
    assert regen.invoked == 0


def test_issue167_old_and_last_continue_only_click_last(monkeypatch):
    old_article = FakeUiaNode("GroupControl", aria_role="article", rect=FakeRect(20, 400, 700, 700))
    old = FakeUiaNode("ButtonControl", name="다시 시도", rect=FakeRect(30, 650, 100, 680))
    old_article.children = [old]
    old.parent = old_article
    last_article = FakeUiaNode("GroupControl", aria_role="article", rect=FakeRect(20, 855, 700, 1198))
    last = FakeUiaNode("ButtonControl", name="다시 시도", rect=FakeRect(30, 1090, 100, 1120))
    last_article.children = [last]
    last.parent = last_article
    chat_input = FakeUiaNode("EditControl", aria_props="multiline=true", rect=FakeRect(20, 1284, 700, 1330))
    doc = FakeUiaNode("DocumentControl", children=[old_article, last_article, chat_input])
    monkeypatch.setattr(cp, "_uia", lambda: _fake_uia(doc))

    assert cp.auto_click_once(101, list(cp.AUTO_CLICK_DEFAULT)) == "다시 시도"
    assert last.invoked == 1 and old.invoked == 0


def test_issue167_retry_reset_time_name_and_prefix_matching(monkeypatch):
    names = list(cp.AUTO_CLICK_DEFAULT)
    assert cp.continue_button_match("계속", names)
    assert not cp.continue_button_match("계속하기", names)
    assert not cp.continue_button_match("재시도", names)
    assert not cp.continue_button_match("재시도 ", names)
    assert not cp.continue_button_match("재시도", [*names, "재시도"])
    assert cp.continue_button_match("재시도: 사용량 제한에 도달했습니다.", names)
    assert cp.continue_button_match("다시 시도: 추가 설명", names)
    assert cp.continue_button_match("Retry", names)

    now = cp.datetime(2026, 12, 20, 10, 39, tzinfo=cp.datetime.now().astimezone().tzinfo)
    label = "재시도: 사용량 제한에 도달했습니다. 오전 10:40에 초기화됩니다."
    assert cp.reset_time_in_label(label, now).hour == 10
    assert cp.reset_time_in_label(label, now).minute == 40
    label_pm = "재시도: 오후 11:50에 초기화됩니다."
    midnight = cp.datetime(2026, 12, 21, 0, 10, tzinfo=now.tzinfo)
    reset = cp.reset_time_in_label(label_pm, midnight)
    assert (reset.day, reset.hour, reset.minute) == (20, 23, 50)

    article = FakeUiaNode("GroupControl", aria_role="article", rect=FakeRect(20, 855, 700, 1198))
    retry = FakeUiaNode("ButtonControl", name=label, rect=FakeRect(30, 1090, 350, 1120))
    article.children = [retry]
    retry.parent = article
    chat_input = FakeUiaNode("EditControl", aria_props="multiline=true", rect=FakeRect(20, 1284, 700, 1330))
    doc = FakeUiaNode("DocumentControl", children=[article, chat_input])
    monkeypatch.setattr(cp, "_uia", lambda: _fake_uia(doc))

    class FakeDateTime:
        @staticmethod
        def now():
            return now

    monkeypatch.setattr(cp, "datetime", FakeDateTime)
    assert cp.auto_click_once(101, names) is None
    FakeDateTime.now = staticmethod(lambda: now.replace(hour=10, minute=41))
    assert cp.auto_click_once(101, names) == label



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


def test_interrupted_resume_types_even_when_setting_is_off_and_confirms_stream(qapp, tmp_path, monkeypatch):
    """ISSUE-156: 순차 이어서의 끊긴 대화는 설정과 무관하게 보내고 답 시작을 기록한다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        chat = "https://claude.ai/chat/15600000-0000-0000-0000-000000000001"
        mgr.windows = {901: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat}}
        mgr.cfg["group_prompts"] = {"미분류": {"continue": "계속"}}
        mgr.replies[901] = {"status": "보낸 뒤 대기", "chat": {"messages": [{"who": "나", "text": "작업"}]}}
        monkeypatch.setattr(cp, "page_url", lambda _h: chat)
        monkeypatch.setattr(cp, "dismiss_popups", lambda _h: [])
        monkeypatch.setattr(cp, "auto_click_once", lambda *_a, **_kw: None)
        monkeypatch.setattr(cp, "find_input", lambda _h: ("input", "입력칸"))
        sent = []
        monkeypatch.setattr(cp, "type_and_send", lambda h, _c, text: sent.append((h, text)) or True)
        monkeypatch.setattr(cp, "get_clipboard", lambda: "before")
        monkeypatch.setattr(cp, "set_clipboard", lambda _value: None)
        monkeypatch.setattr(cp, "is_streaming", lambda _h: next(streaming))
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 99.0)
        streaming = iter([False, False, True])  # continue_interrupted·run_group_mode 전엔 멈춰 있고, 보낸 뒤 답 시작
        logs = []
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
        monkeypatch.setattr(mgr, "mark_chat_active_for_title", lambda *_a: None)
        monkeypatch.setattr(mgr, "notify", lambda *_a: None)

        mgr._start_resume_session(["Profile 1"])
        mgr.resume_session["active"].add("Profile 1")
        mgr.continue_interrupted(901, send=True)

        assert mgr.cfg["continue_by_typing"] is False
        assert sent == [(901, "계속")]
        assert any(title == "② 계속 일괄 진행" and "보냄 · 답 시작 확인 (ISSUE-156)" in lines[0]
                   for title, lines in logs)
        assert mgr.resume_session is None
    finally:
        mgr.close()


def test_resume_accounts_parallel_open_respects_pc_limits_and_deadline_from_open(qapp, tmp_path, monkeypatch):
    """ISSUE-179: 소진 계정을 pc_limits 안에서 한꺼번에 열고, 넘치면 한 창 끝날 때 다음 창을 연다. 기한은 창 뜬 뒤 3분."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        records = {
            "Profile 1": {"state": "interrupted", "url": "https://claude.ai/chat/1"},
            "Profile 2": {"state": "done", "url": "https://claude.ai/chat/2"},
            "Profile 3": {"state": "asking", "url": "https://claude.ai/chat/3"},
        }
        monkeypatch.setattr(mgr, "closed_state", lambda key: records.get(key))
        monkeypatch.setattr(mgr, "save", lambda: None)
        monkeypatch.setattr(mgr, "pc_limit", lambda name, default: 2 if name == "max_windows" else default)
        launches = []
        def launch_all():
            while mgr.launch_queue:
                launches.append(mgr.launch_queue.pop(0)[0])
        monkeypatch.setattr(mgr, "launch_next", launch_all)
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: fn() if ms == 0 else None)

        mgr.resume_accounts([(key, "") for key in records], continue_interrupted=True)
        assert launches == ["Profile 1", "Profile 2"]
        assert mgr.resume_session["queue"] == [("Profile 3", "")]
        assert set(mgr.resume_session["active"]) == {"Profile 1", "Profile 2"}
        assert mgr.resume_timer.isActive()

        # 창이 요청 100초 뒤에 뜬 경우: 기한은 요청 시각이 아니라 창 뜬 시각 + 180초
        opened_at = cp.time.time() + 100.0
        mgr.windows[901] = {"key": "Profile 1", "folder": "Profile 1", "chat_url": ""}
        monkeypatch.setattr(mgr, "_dispatch_resume_read", lambda _h: None)
        mgr.resume_tick(now=opened_at)
        assert mgr._resume_opened_at["Profile 1"] == opened_at
        assert abs(mgr.pending_continue["Profile 1"] - (opened_at + 180.0)) < 0.01

        mgr._resume_finish("Profile 1", "보냄 확인")
        assert launches == ["Profile 1", "Profile 2", "Profile 3"]
        assert set(mgr.resume_session["active"]) == {"Profile 2", "Profile 3"}

        # 모두 끝나면 1초 타이머 멈춤
        mgr._resume_finish("Profile 2", "이어 갈 것 없음")
        mgr._resume_finish("Profile 3", "단추 누름")
        assert mgr.resume_session is None
        assert not mgr.resume_timer.isActive()
    finally:
        mgr.close()


def test_interrupted_button_fallback_and_question_no_typing(qapp, tmp_path, monkeypatch):
    """ISSUE-156·179: 단추가 있으면 누르기만 하고 질문·끝난 대화는 입력하지 않는다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        chat = "https://claude.ai/chat/15600000-0000-0000-0000-000000000002"
        mgr.windows = {901: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat}}
        mgr.replies[901] = {"status": "보낸 뒤 대기", "chat": {"messages": [{"who": "나", "text": "작업"}]}}
        monkeypatch.setattr(cp, "page_url", lambda _h: chat)
        monkeypatch.setattr(cp, "dismiss_popups", lambda _h: [])
        monkeypatch.setattr(cp, "auto_click_once", lambda *_a, **_kw: "다시 시도")
        monkeypatch.setattr(cp, "get_clipboard", lambda: "before")
        monkeypatch.setattr(cp, "set_clipboard", lambda _value: None)
        monkeypatch.setattr(mgr, "mark_chat_active_for_title", lambda *_a: None)
        monkeypatch.setattr(mgr, "notify", lambda *_a: None)
        monkeypatch.setattr(cp, "find_input", lambda *_a: (_ for _ in ()).throw(AssertionError("입력 금지")))
        mgr._start_resume_session(["Profile 1"])
        mgr.resume_session["active"].add("Profile 1")
        mgr.continue_interrupted(901, send=True)
        assert mgr.resume_session is None

        watch = []
        monkeypatch.setattr(mgr, "note_watch_result", lambda _h, value: watch.append(value))
        monkeypatch.setattr(cp, "auto_click_once", lambda *_a, **_kw: None)
        mgr.continue_interrupted(901, send=False)
        assert watch[-1] == "이어 갈 것 없음(질문·끝난 대화) (ISSUE-156)"
    finally:
        mgr.close()


def test_interrupted_missing_button_logs_nearby_names_masked(qapp, tmp_path, monkeypatch):
    """ISSUE-156·179: 단추를 못 찾은 끊긴 대화는 가까운 단추 이름을 마스킹해 남긴다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {901: {"key": "Profile 1", "folder": "Profile 1", "chat_url": "https://claude.ai/chat/x"}}
        logs = []
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
        monkeypatch.setattr(cp, "near_last_button_names", lambda *_a: ["다시 시도", "user@example.com"])
        monkeypatch.setattr(mgr, "run_group_mode", lambda *_a, **_kw: ([], ["계정1 — 누를 단추 없음(입력 안 함)"]))
        monkeypatch.setattr(mgr, "notify", lambda *_a: None)
        monkeypatch.setattr(cp, "auto_click_once", lambda *_a, **_kw: None)
        monkeypatch.setattr(cp, "page_url", lambda _h: "https://claude.ai/chat/x")
        monkeypatch.setattr(cp, "dismiss_popups", lambda _h: [])
        monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
        mgr._start_resume_session(["Profile 1"])
        mgr.resume_session["active"].add("Profile 1")
        mgr.continue_interrupted(901, send=True)
        title, lines = next((t, lines) for t, lines in logs if t.startswith("소진으로 연 창 근처 단추"))
        assert "다시 시도" in lines[0]
        assert "@example.com" not in lines[0]
    finally:
        mgr.close()


def test_interrupted_send_without_reply_start_is_logged_as_failure(qapp, tmp_path, monkeypatch):
    """ISSUE-156·179: 보냈지만 20초 안 답 시작을 확인하지 못하면 1초 타이머에서 실패 신호를 남긴다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {901: {"key": "Profile 1", "folder": "Profile 1", "chat_url": "https://claude.ai/chat/x"}}
        mgr.cfg["group_prompts"] = {"미분류": {"continue": "다음"}}
        monkeypatch.setattr(mgr, "run_group_mode", lambda *_a, **_kw: (["계정1 — '다음' 보냄"], []))
        monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
        monkeypatch.setattr(cp, "auto_click_once", lambda *_a, **_kw: None)
        monkeypatch.setattr(cp, "page_url", lambda _h: "https://claude.ai/chat/x")
        monkeypatch.setattr(cp, "dismiss_popups", lambda _h: [])
        monkeypatch.setattr(mgr, "_dispatch_resume_read", lambda _h: None)
        monkeypatch.setattr(mgr, "notify", lambda *_a: None)
        logs = []
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
        mgr._start_resume_session(["Profile 1"])
        mgr.resume_session["active"].add("Profile 1")

        mgr.continue_interrupted(901, send=True)
        assert "Profile 1" in mgr._resume_reply_watch
        # 아직 20초 전이면 대기 중
        mgr._check_resume_reply_watch(now=cp.time.time() + 5.0)
        assert "Profile 1" in mgr._resume_reply_watch
        # 20초 지남 → 실패
        mgr._check_resume_reply_watch(now=cp.time.time() + 25.0)

        assert any(title == "② 계속 일괄 진행" and
                   lines == ["실패 계정1 — '다음' 보냈는데 답 시작이 안 보임 (ISSUE-156)"]
                   for title, lines in logs)
        assert mgr.resume_session is None
    finally:
        mgr.close()


def test_resume_ready_order_button_and_serial_typing_non_blocking_watch(qapp, tmp_path, monkeypatch):
    """ISSUE-179: 준비된 순서대로 단추를 누르고, 입력이 필요한 두 창은 하나씩(앞 confirm_sent 뒤 다음), 답 확인은 비차단."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        chat1 = "https://claude.ai/chat/17900000-0000-0000-0000-000000000001"
        chat2 = "https://claude.ai/chat/17900000-0000-0000-0000-000000000002"
        chat3 = "https://claude.ai/chat/17900000-0000-0000-0000-000000000003"
        mgr.windows = {
            901: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat1},
            902: {"key": "Profile 2", "folder": "Profile 2", "chat_url": chat2},
            903: {"key": "Profile 3", "folder": "Profile 3", "chat_url": chat3},
        }
        mgr.cfg["group_prompts"] = {"미분류": {"continue": "계속"}}
        monkeypatch.setattr(mgr, "notify", lambda *_a: None)
        monkeypatch.setattr(mgr, "mark_chat_active_for_title", lambda *_a: None)
        monkeypatch.setattr(cp, "dismiss_popups", lambda _h: [])
        monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 99.0)
        monkeypatch.setattr(cp, "page_url", lambda h: mgr.windows[h]["chat_url"])
        monkeypatch.setattr(mgr, "_dispatch_resume_read", lambda _h: None)
        cp.reset_confirm_signals()
        logs = []
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))

        # Profile 2 만 단추 있음, 1·3 은 단추 없어 입력 필요
        now_box = [1000.0]
        monkeypatch.setattr(cp.time, "time", lambda: now_box[0])
        mgr._start_resume_session(["Profile 1", "Profile 2", "Profile 3"])
        mgr.resume_session["active"].update({"Profile 1", "Profile 2", "Profile 3"})
        mgr.pending_continue = {
            "Profile 1": now_box[0] + 180,
            "Profile 2": now_box[0] + 180,
            "Profile 3": now_box[0] + 180,
        }
        mgr.pending_send = {"Profile 1", "Profile 2", "Profile 3"}
        monkeypatch.setattr(cp, "auto_click_once", lambda h, _n: "계속" if h == 902 else None)
        typed_order = []
        def fake_run(mode, targets, **_kw):
            h = targets[0]
            typed_order.append(h)
            return ([f"{h} — '계속' 보냄"], [])
        monkeypatch.setattr(mgr, "run_group_mode", fake_run)

        # Profile 2 가 먼저 준비됨 → 1번 기다리지 않고 즉시 누름
        now_box[0] = 1001.0
        mgr.replies[902] = {"status": "보낸 뒤 대기", "chat": {"messages": [{"who": "나", "text": "x"}]}}
        mgr.check_pending_continue(902, now=True)
        assert "Profile 2" not in mgr.pending_continue
        assert any("단추 누름 (ISSUE-179)" in t for t, _ in logs)

        # 1번과 3번은 둘 다 입력 필요 — 1번이 confirm_sent(run_group_mode 완료) 된 뒤 3번 진행, 답 시작 확인은 비차단
        now_box[0] = 1002.0
        mgr.replies[901] = {"status": "보낸 뒤 대기", "chat": {"messages": [{"who": "나", "text": "x"}]}}
        mgr.replies[903] = {"status": "보낸 뒤 대기", "chat": {"messages": [{"who": "나", "text": "x"}]}}
        mgr.check_pending_continue(901, now=True)
        mgr.check_pending_continue(903, now=True)
        qapp.processEvents()
        assert typed_order == [901, 903]
        assert {"Profile 1", "Profile 3"} <= set(mgr._resume_reply_watch)

        # 답 시작이 확인되면 둘 다 '보냄 확인' 및 요약 로그 기록
        mgr.replies[901] = {"status": "답하는 중", "chat": {"messages": [{"who": "나", "text": "x"}], "streaming": True}}
        mgr.replies[903] = {"status": "답하는 중", "chat": {"messages": [{"who": "나", "text": "x"}], "streaming": True}}
        now_box[0] = 1003.0
        mgr._check_resume_reply_watch(1003.0)
        assert mgr.resume_session is None
        assert sum(1 for t, _ in logs if t.startswith("확인 신호 — 소진 이어서 한 창 ")) >= 2
        assert any(t.startswith("소진 이어서 끝 — 성공 3 · 이어 갈 것 없음 0 · 못 함 0 · 전체 ") and t.endswith("(ISSUE-179)")
                   for t, _ in logs)
    finally:
        mgr.close()


def test_resume_wake_after_2s_retry_5s_skips_typing_and_render_flags(qapp, tmp_path, monkeypatch):
    """ISSUE-179: 못 읽는 창은 주소 없어도 2초 뒤 깨우고 5초마다 다시, 입력 중엔 건너뜀, RENDER_FLAGS 확인."""
    assert "--force-renderer-accessibility" in cp.RENDER_FLAGS
    assert cp._has_render_flags("--disable-features=CalculateNativeWinOcclusion") is True
    assert cp._has_render_flags("--force-renderer-accessibility") is True
    assert cp._has_render_flags("--no-flags") is False

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {910: {"key": "Profile 1", "folder": "Profile 1", "chat_url": ""}}
        mgr.pending_continue["Profile 1"] = cp.time.time() + 180
        mgr._resume_opened_at["Profile 1"] = 100.0
        monkeypatch.setattr(mgr, "_dispatch_resume_read", lambda _h: None)
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 555)
        fronts = []
        monkeypatch.setattr(cp, "activate", lambda hwnd: pytest.fail("창을 앞으로 꺼냄(ISSUE-209)"))
        monkeypatch.setattr(cp.quiet_view, "show", lambda hwnd: fronts.append(hwnd) or True)
        monkeypatch.setattr(cp.quiet_view, "hide", lambda hwnd: fronts.append(("back", hwnd)))
        monkeypatch.setattr(cp, "page_url", lambda _h: "")
        monkeypatch.setattr(cp, "read_messages", lambda _h: None)

        # 1.5초: 아직 안 깨움
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 99.0)
        mgr.resume_tick(now=101.5)
        assert fronts == []

        # 2.1초, 사람이 입력 중(< TYPING_IDLE): 이번 차례 건너뜀
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 0.5)
        mgr.resume_tick(now=102.1)
        assert fronts == []

        # 2.5초, 입력 멈춤: 깨움 시작(비차단 QTimer — 아직 restore 전)
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 99.0)
        monkeypatch.setattr(cp.time, "time", lambda: 102.5)
        mgr.resume_tick(now=102.5)
        assert fronts == [910]
        assert 910 in mgr._resume_waking
        # 16번 폴링 끝나면 원래 모양으로
        for _ in range(cp.RESUME_WAKE_MAX_POLLS):
            mgr._wake_poll_tick(910)
        assert fronts == [910, ("back", 910)]
        assert 910 not in mgr._resume_waking

        # 5초 전(106.0)엔 다시 안 깨움, 5초 뒤(108.0)엔 다시 깨움
        monkeypatch.setattr(cp.time, "time", lambda: 106.0)
        mgr.resume_tick(now=106.0)
        assert fronts.count(910) == 1
        monkeypatch.setattr(cp.time, "time", lambda: 108.0)
        mgr.resume_tick(now=108.0)
        assert fronts.count(910) == 2
        mgr._finish_wake(910, None, "정리")
    finally:
        mgr.close()


def test_batch_continue_keeps_configured_buttons_only_behavior(qapp, tmp_path, monkeypatch):
    """ISSUE-156 회귀: 메뉴의 여러 창 일괄 진행은 설정 False일 때 입력하지 않는다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        chat1 = "https://claude.ai/chat/15600000-0000-0000-0000-000000000011"
        chat2 = "https://claude.ai/chat/15600000-0000-0000-0000-000000000012"
        mgr.windows = {
            901: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat1},
            902: {"key": "Profile 2", "folder": "Profile 2", "chat_url": chat2},
        }
        monkeypatch.setattr(cp, "page_url", lambda h: chat1 if h == 901 else chat2)
        monkeypatch.setattr(cp, "dismiss_popups", lambda _h: [])
        monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
        monkeypatch.setattr(cp, "auto_click_once", lambda *_a, **_kw: None)
        monkeypatch.setattr(cp, "find_input", lambda *_a: (_ for _ in ()).throw(AssertionError("일괄 입력 금지")))
        logs = []
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))

        done, failed = mgr.run_group_mode("continue", [901, 902], quiet=True)
        assert done == [] and len(failed) == 2
        assert mgr.cfg["continue_by_typing"] is False
        assert all("누를 단추 없음(입력 안 함)" in line for line in failed)
    finally:
        mgr.close()


def test_issue167_colon_variant_only_for_continue_names():
    """'재시도: …' 는 이어서 단추 목록으로 부를 때만 — 권한 '항상 허용' 누르기와 섞이지 않게(총괄 검토)."""
    label = "재시도: 사용량 제한에 도달했습니다. 오전 10:40에 초기화됩니다."
    assert cp.continue_button_match(label, cp.AUTO_CLICK_DEFAULT)
    assert not cp.continue_button_match(label, list(cp.ALLOW_ALWAYS_NAMES))
    assert not cp.continue_button_match(label, list(cp.ALLOW_ONCE_NAMES))
    assert not cp.continue_button_match("재시도", cp.AUTO_CLICK_DEFAULT)


def test_resume_force_minute_and_resuming_mark(qapp, tmp_path, monkeypatch):
    """ISSUE-180: 소진 이어서를 누른 뒤 1분은 입력 중이어도 깨우기·입력을 미루지 않고, 처리 중 계정은 '이어서 중'."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 0.5)   # 사람이 계속 입력 중
        mgr._resume_force_until = 0.0
        assert mgr._resume_user_blocks() is True
        mgr._start_resume_session(["Profile 1"])
        assert mgr._resume_user_blocks() is False                    # 누른 뒤 1분 안
        mgr._resume_force_until = cp.time.time() - 1
        assert mgr._resume_user_blocks() is True                     # 1분 지나면 다시 기다림

        assert mgr.is_resuming("Profile 1") is False
        mgr.pending_continue["Profile 1"] = cp.time.time() + 60
        assert mgr.is_resuming("Profile 1") is True
        mgr.pending_continue.clear()
        mgr._resume_typing_queue = [{"key": "Profile 2"}]
        assert mgr.is_resuming("Profile 2") is True
        assert mgr.is_resuming(None) is False
    finally:
        mgr.resume_session = None
        mgr._resume_typing_queue = []
        mgr.close()


def test_daily_browser_line_skips_children_and_automation_chrome():
    """자동화 크롬(9222)을 평소 크롬으로 보면 '가려진 창도 그리기' 안내가 틀린다(ISSUE-064)."""
    exe = '"C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe"'
    assert cp._is_daily_browser_line(f"{exe} --profile-directory=Default --source-shortcut-location=taskbar") is True
    assert cp._is_daily_browser_line(f"{exe} --type=renderer") is False
    assert cp._is_daily_browser_line(f"{exe} --remote-debugging-port=9222 --user-data-dir=C:\\x\\chrome-9222") is False
