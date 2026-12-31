"""ISSUE-279: 답을 창 뒤에서 보낸다 — 클립보드·키 입력 없이, 단추를 누른 뒤에는 옛 방식으로 다시 보내지 않는다."""
import pytest
import chrome_profiles as cp
from test_quiet_open import _bare_manager

TEXT = "첫 줄 `코드`\n\n둘째 줄"
URL = "https://claude.ai/chat/a"


class Screen:
    """입력칸·보내기 단추·앞 창 대역. 크롬처럼 넣거나 누르면 그 창(22)이 스스로 앞에 나온다."""

    def __init__(self, monkeypatch):
        self.box, self.front, self.now = "", 11, 0.0
        self.sent, self.fronted, self.old_way, self.clip = [], [], [], []
        self.keep = lambda text: text      # 칸에 실제로 들어가는 글
        self.press = self.go
        self.readonly = self.IsReadOnly = False
        for name, fn in {"find_input": lambda _h: (self, "칸"), "read_input_draft": lambda _h: " ".join(self.box.split()),
                         "unsent_send_button": lambda _h: self.Button(self) if self.box else None,
                         "user_picked_window": lambda _h: False, "keep_foreground": self.back,
                         "page_url": lambda _h: URL, "extract_chat_url": lambda u: u, "dismiss_popups": lambda _h: [],
                         "is_streaming": lambda _h: False, "activate": self.come, "type_and_send": self.old,
                         "get_clipboard": lambda: "복사해 둔 것", "set_clipboard": self.clip.append,
                         "run_in_claude_tab": lambda _h, go: go(), "confirm_signal": lambda *_a, **_k: None}.items():
            monkeypatch.setattr(cp, name, fn)
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: self.front)
        monkeypatch.setattr(cp.win32gui, "IsIconic", lambda _h: False)
        monkeypatch.setattr(cp.time, "sleep", self.tick)
        monkeypatch.setattr(cp.time, "monotonic", lambda: self.now)
        cp._sent_quietly.clear()

    class Button:
        def __init__(self, screen): self.screen = screen
        def GetInvokePattern(self): return self
        def Invoke(self, waitTime): self.screen.press()

    def tick(self, seconds): self.now += seconds
    def GetValuePattern(self): return self
    def SetValue(self, text, waitTime=0): self.box, self.front = self.keep(text), 22
    def go(self): self.sent.append(self.box); self.box, self.front = "", 22
    def back(self, home): self.fronted.append(home); self.front = home
    def come(self, hwnd): self.front = hwnd; return True
    def old(self, *_a, **_k): self.old_way.append(1); return True


@pytest.fixture
def screen(monkeypatch):
    return Screen(monkeypatch)


def test_sends_behind_and_gives_window_back(screen):
    assert cp.send_behind(22, TEXT) is True
    assert screen.sent == [TEXT] and screen.front == 11 and screen.fronted == [11, 11]


def test_put_only_does_not_press(screen):
    assert cp.send_behind(22, TEXT, send=False) is True
    assert screen.box == TEXT and not screen.sent


def test_text_that_went_in_wrong_is_not_sent(screen):
    screen.keep = lambda text: text[:5]
    assert cp.send_behind(22, TEXT) is None and not screen.sent


def test_pressed_but_still_there_never_falls_back(screen):
    """단추를 눌렀는데 남아 있으면 옛 방식으로 다시 보내지 않는다(두 번 가지 않게)."""
    presses = []
    screen.press = lambda: presses.append(1)
    assert cp.send_behind(22, TEXT) is False and presses == [1]
    assert "보내기 단추가 남음" in cp._typing_why[22]


def test_error_while_pressing_never_falls_back(screen):
    def boom():
        raise RuntimeError
    screen.press = boom
    assert cp.send_behind(22, TEXT) is False


def test_busy_hands_put_nothing_and_ask_again(screen, monkeypatch):
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 0.0)
    assert cp.send_behind(22, TEXT) is False
    assert cp._typing_interrupted[22] and not screen.box


def test_text_changed_before_press_is_left_alone(screen, monkeypatch):
    """넣은 뒤 선생님이 고치시면 누르지도, 옛 방식으로 덮지도 않는다."""
    idles = iter([9.0, 0.0])

    def idle():
        value = next(idles, 9.0)
        if value == 0.0:
            screen.box += " 더 적음"
        return value
    monkeypatch.setattr(cp, "user_idle_seconds", idle)
    assert cp.send_behind(22, TEXT) is False
    assert not screen.sent and screen.box.endswith("더 적음")


def test_window_the_teacher_picked_stays_in_front(screen, monkeypatch):
    monkeypatch.setattr(cp, "user_picked_window", lambda _h: screen.front == 22)
    cp._do_behind(22, lambda: screen.SetValue("글"))
    assert screen.front == 22 and not screen.fronted


def _manager():
    mgr = _bare_manager()
    mgr._note_hands = mgr._watch_sent_window = mgr.mark_chat_active_for_title = lambda *_a: None
    mgr.set_work_chat = lambda *_a: None
    return mgr


def test_reply_goes_behind_without_touching_clipboard(screen):
    mgr = _manager()
    assert mgr.reply_from_dashboard(22, TEXT, URL) is True
    assert screen.sent == [TEXT] and not screen.old_way and not screen.clip


def test_reply_falls_back_only_when_nothing_was_sent(screen):
    mgr = _manager()
    screen.keep = lambda _text: ""
    assert mgr.reply_from_dashboard(22, TEXT, URL) is True
    assert screen.old_way == [1] and screen.clip == ["복사해 둔 것"]


def test_reply_does_not_fall_back_after_press(screen):
    mgr = _manager()
    screen.press = lambda: None
    assert mgr.reply_from_dashboard(22, TEXT, URL) is False
    assert not screen.old_way and "보내기 단추가 남음" in mgr._last_reply_error


def test_files_use_attach_behind_first(screen, monkeypatch, tmp_path):
    """ISSUE-291: 파일이 있어도 attach_behind → send_behind 로 먼저 보낸다."""
    f = tmp_path / "a.png"
    f.write_bytes(b"img")
    attached = []
    monkeypatch.setattr(cp, "attach_behind", lambda h, files, timeout=90: attached.extend(files) or "")
    mgr = _manager()
    assert mgr.reply_from_dashboard(22, TEXT, URL, files=[str(f)]) is True
    assert attached == [str(f)] and screen.sent == [TEXT] and not screen.old_way


def test_busy_hands_wait_for_another_turn(screen, monkeypatch):
    mgr = _manager()
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 0.0)
    assert mgr.reply_from_dashboard(22, TEXT, URL, retry=True) is False
    assert mgr._last_reply_error == cp.INTERRUPTED and not screen.old_way
