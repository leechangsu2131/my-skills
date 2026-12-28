"""ISSUE-270: 글을 붙인 뒤 앞 창이 바뀌면 다시 보내지 않고 그 자리에서 단추로 끝낸다."""
import pytest
import chrome_profiles as cp
from test_quiet_open import _bare_manager

REASON_EMPTY = "붙이기 전에 다른 창으로 넘어감"
REASON_UNKNOWN = "붙인 뒤 다른 창으로 넘어감 · 들어갔는지 모름"
REASON_NO_BUTTON = "붙인 뒤 다른 창으로 넘어감 · 보내기 단추를 못 찾음"

class Button:
    def __init__(self, on_invoke=None):
        self.calls = 0
        self.on_invoke = on_invoke

    def GetInvokePattern(self):
        return self

    def Invoke(self):
        self.calls += 1
        if self.on_invoke:
            self.on_invoke()

def _typing(monkeypatch, *, fronts=(22, 22, 99), draft="text"):
    keys = []
    front_values = list(fronts)
    def foreground():
        return front_values.pop(0) if len(front_values) > 1 else front_values[0]
    monkeypatch.setattr(cp.off_ui, "wait_free", lambda: None)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", foreground)
    monkeypatch.setattr(cp, "focus_input", lambda *_: True)
    monkeypatch.setattr(cp, "set_clipboard", lambda _text: None)
    monkeypatch.setattr(cp, "press_keys", lambda _mods, key: keys.append(key))
    monkeypatch.setattr(cp, "press_ctrl_v", lambda: keys.append("paste"))
    monkeypatch.setattr(cp.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(cp, "read_input_draft", lambda _hwnd: draft)
    monkeypatch.setattr(cp, "shown_count", lambda *_: 0)
    monkeypatch.setattr(cp, "unsent_send_button", lambda _hwnd: None)
    monkeypatch.setattr(cp, "confirm_signal", lambda *_a, **_kw: None)
    cp._typing_interrupted.pop(22, None)
    cp._typing_why.pop(22, None)
    cp._attached_at.clear()
    return keys

def test_there_send_uses_one_button_and_never_enter(monkeypatch):
    visible = [True]
    button = Button(lambda: visible.__setitem__(0, False))
    keys = _typing(monkeypatch)
    monkeypatch.setattr(cp, "unsent_send_button", lambda _h: button if visible[0] else None)
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text)))
    assert cp.type_and_send(22, None, "text") is True
    assert button.calls == 1 and cp.win32con.VK_RETURN not in keys
    assert signals == [(270, "앞 창이 바뀌어도 단추로 보냄")]

def test_there_send_false_does_not_click(monkeypatch):
    button = Button()
    keys = _typing(monkeypatch)
    monkeypatch.setattr(cp, "unsent_send_button", lambda _h: button)
    assert cp.type_and_send(22, None, "text", send=False) is True
    assert button.calls == 0 and cp.win32con.VK_RETURN not in keys

@pytest.mark.parametrize("draft, interrupted", [("", True), ("different", False), (None, False)])
def test_empty_and_unknown_are_distinguished(monkeypatch, draft, interrupted):
    keys = _typing(monkeypatch, draft=draft)
    assert cp.type_and_send(22, None, "text") is False
    assert bool(cp._typing_interrupted.get(22)) is interrupted
    if interrupted:
        assert cp._typing_why[22] == REASON_EMPTY
    else:
        assert 22 not in cp._typing_interrupted
        assert cp._typing_why[22] == REASON_UNKNOWN
    assert cp.win32con.VK_RETURN not in keys

def test_no_send_button_is_not_success(monkeypatch):
    keys = _typing(monkeypatch)
    assert cp.type_and_send(22, None, "text") is False
    assert cp._typing_why[22] == REASON_NO_BUTTON
    assert cp.win32con.VK_RETURN not in keys

def test_long_paste_detects_new_card(monkeypatch):
    keys = _typing(monkeypatch, fronts=(22, 22, 22, 99), draft="")
    counts = iter([3, 4])
    monkeypatch.setattr(cp, "shown_count", lambda *_: next(counts, 4))
    visible = [True]
    button = Button(lambda: visible.__setitem__(0, False))
    monkeypatch.setattr(cp, "unsent_send_button", lambda _h: button if visible[0] else None)
    assert cp.type_and_send(22, None, "long text " * 200) is True
    assert button.calls == 1 and cp.win32con.VK_RETURN not in keys

def test_pre_paste_switch_that_returns_is_still_marked(monkeypatch):
    # Mismatch observed after clipboard setup; next foreground read has returned.
    keys = _typing(monkeypatch, fronts=(99, 22))
    assert cp.type_and_send(22, None, "text") is False
    assert cp._typing_interrupted[22] is True
    assert cp._typing_why[22] == REASON_EMPTY
    assert "paste" not in keys

def test_invoke_exception_waits_and_accepts_button_disappearance(monkeypatch):
    visible = [True]
    class RaisingButton(Button):
        def Invoke(self):
            self.calls += 1
            visible[0] = False
            raise RuntimeError("mock invoke exception")
    button = RaisingButton()
    monkeypatch.setattr(cp, "unsent_send_button", lambda _h: button if visible[0] else None)
    monkeypatch.setattr(cp.time, "sleep", lambda _seconds: None)
    assert cp.confirm_sent(22, wait=0) is True
    assert button.calls == 1

def test_run_assign_tells_why(monkeypatch):
    mgr = _bare_manager()
    mgr.windows = {22: {"chat_url": ""}}
    mgr._notices = []
    mgr.notify = lambda *_a, **_kw: None
    mgr.label = lambda _h: "test"
    mgr.assign_project_of = lambda *_: ("project", "")
    mgr.reach_project = lambda *_a, **_kw: ("url", "")
    mgr.progress = lambda *_a, **_kw: None
    mgr.pump = lambda *_a: None
    monkeypatch.setattr(cp.off_ui, "run", lambda fn: fn())
    monkeypatch.setattr(cp, "get_clipboard", lambda: None)
    monkeypatch.setattr(cp, "find_input", lambda _h: (object(), "input"))
    monkeypatch.setattr(cp, "type_and_send", lambda h, *_a, **_kw: bool(cp._typing_why.update({h: "보내기 단추가 남음"})))
    cp._typing_interrupted.pop(22, None)
    monkeypatch.setattr(cp, "automation_log", lambda *_a: None)
    monkeypatch.setattr(cp, "confirm_signal", lambda *_a, **_kw: None)
    monkeypatch.setattr(cp, "keep_foreground", lambda *_a: None)
    mgr.run_assign(22, "group", "T1", "title", "body", True, project="project", quiet=True)
    assert mgr._last_assign_error == "프로젝트 입력칸에 글을 못 넣음 · 보내기 단추가 남음"


def test_long_text_without_visible_card_is_not_resent(monkeypatch):
    """긴 글은 카드로 바뀌었는데 못 읽은 것일 수 있다 — '안 들어감'이라며 다시 보내면 두 번 간다."""
    _typing(monkeypatch, fronts=(22, 22, 22, 99), draft="")
    assert cp.type_and_send(22, None, "긴 글 " * 400) is False
    assert 22 not in cp._typing_interrupted and cp._typing_why[22] == REASON_UNKNOWN


def test_teacher_pressed_enter_meanwhile_is_success(monkeypatch):
    keys = _typing(monkeypatch)
    drafts = iter(["text"])
    monkeypatch.setattr(cp, "read_input_draft", lambda _h: next(drafts, ""))
    assert cp.type_and_send(22, None, "text") is True
    assert cp.win32con.VK_RETURN not in keys


def test_button_that_stays_is_pressed_once_and_told_apart(monkeypatch):
    button = Button()
    _typing(monkeypatch)
    monkeypatch.setattr(cp, "unsent_send_button", lambda _h: button)
    assert cp.type_and_send(22, None, "text") is False
    assert button.calls == 1 and cp._typing_why[22].endswith("보내기 단추가 남음")
    assert 22 not in cp._typing_interrupted


@pytest.mark.parametrize("second", [True, False])
def test_focus_is_tried_twice_when_window_stays_in_front(monkeypatch, second):
    keys = _typing(monkeypatch, fronts=(22,))
    tries = iter([False, second])
    monkeypatch.setattr(cp, "focus_input", lambda *_: next(tries))
    monkeypatch.setattr(cp, "confirm_sent", lambda _h: True)
    assert cp.type_and_send(22, None, "text") is second
    assert keys.count("paste") == int(second)
    assert cp._typing_why.get(22) == (None if second else "입력칸에 초점을 못 줌")


def test_failed_send_button_is_not_retried():
    assert not cp._is_retryable_resume_failure("입력칸에 못 넣음", "보내기 단추가 남음(글은 칸에 있음)")
    assert cp._is_retryable_resume_failure("입력칸에 못 넣음", "(계속 단추 없음)")
