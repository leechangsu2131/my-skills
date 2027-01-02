"""ISSUE-298: 웹 읽기 허용 창('거부 · 이 웹사이트에서 항상 허용 · 한 번 허용')에서 두 시간 멈춤."""
from types import SimpleNamespace

import pytest

import chrome_profiles as cp
import failure_watch as fw
import stuck_watch as sw

URL = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
# 실제 화면 글 꼴(01-02). 앞의 영어 물음은 AI 가 그 주소에 묻는 말 — '사용하려고'·'승인 필요'가 없다
SCREEN = ("… What are the opening hours listed on this page? 거부 이 웹사이트에서 항상 허용 "
          "한 번 허용 원치 않는 권한 요청 신고")
BUTTONS = ["거부", "이 웹사이트에서 항상 허용", "한 번 허용"]


def _scanner(monkeypatch, level, buttons, have=None):
    """have = 화면에 실제로 있어 눌리는 단추(없으면 buttons)."""
    logs, pressed = [], []
    have = buttons if have is None else have

    def click(_hwnd, names, **_kw):
        hit = next((n for n in names if n in have), None)
        if hit:
            pressed.append(hit)
        return hit

    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    monkeypatch.setattr(cp.win32gui, "GetWindowText", lambda _h: "172 - Claude")
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 172)
    monkeypatch.setattr(cp, "is_foreground_window", lambda h: True)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 60.0)
    monkeypatch.setattr(cp, "auto_click_once", click)
    monkeypatch.setattr(cp, "_CONFIRM_SIGNAL_LAST", {})
    fw.reset()
    scanner = cp.TextScanner()
    scanner.allow_level = level
    scanner.window_names[172] = "172"
    scanner._allow_chat[172] = URL
    monkeypatch.setattr(scanner, "_permission_allow_buttons", lambda _h: list(buttons))
    return scanner, logs, pressed


@pytest.mark.parametrize("level", ["all", "scope"])
def test_web_fetch_dialog_is_allowed_always_for_this_site(monkeypatch, level):
    scanner, logs, pressed = _scanner(monkeypatch, level, BUTTONS)
    assert scanner.try_allow(172, SCREEN) == ("always", "웹", "fetch")
    assert pressed == ["이 웹사이트에서 항상 허용"]
    assert [t for t, _ in logs] == ["확인 신호 — 웹 읽기 허용: 172 (ISSUE-298)"]


def test_web_fetch_dialog_is_not_pressed_when_notify_only(monkeypatch):
    scanner, logs, pressed = _scanner(monkeypatch, "notify", BUTTONS)
    assert scanner.try_allow(172, SCREEN) == ("ask", "웹", "fetch")
    assert pressed == []
    assert not any("확인 신호" in t for t, _ in logs)


@pytest.mark.parametrize("missing", BUTTONS)
def test_web_fetch_needs_all_three_buttons(monkeypatch, missing):
    scanner, _logs, pressed = _scanner(monkeypatch, "all", [b for b in BUTTONS if b != missing])
    assert scanner.try_allow(172, SCREEN) is None and pressed == []


@pytest.mark.parametrize("text", [
    "이 웹사이트에서 항상 허용을 누를지는 선생님이 정하시면 됩니다. 허용해 드릴까요?",
    SCREEN,   # 이 이슈를 이야기하는 대화 — 글은 똑같아도 단추가 없다
])
def test_words_in_chat_are_not_pressed(monkeypatch, text):
    scanner, logs, pressed = _scanner(monkeypatch, "all", [])
    assert scanner.try_allow(172, text) is None and pressed == [] and logs == []


class _Found:
    def __init__(self, names):
        self.names, self.Length = names, len(names)

    def GetElement(self, i):
        return self.names[i]


def _fake_uia(monkeypatch, names):
    doc = SimpleNamespace(FindAll=lambda *_a: _Found(names))
    window = SimpleNamespace(Element=SimpleNamespace(FindFirst=lambda *_a: doc))
    control = SimpleNamespace(CreateControlFromElement=lambda n: SimpleNamespace(
        Name=n, IsEnabled=True, IsOffscreen=False))
    auto = SimpleNamespace(ControlFromHandle=lambda _h: window, Control=control,
                           PropertyId=SimpleNamespace(ControlTypeProperty=1),
                           ControlType=SimpleNamespace(DocumentControl=2, ButtonControl=3))
    monkeypatch.setattr(cp, "_uia", lambda: (auto, SimpleNamespace(CreatePropertyCondition=lambda *_a: None)))


def test_settings_buttons_and_thinking_summaries_are_not_permission_buttons(monkeypatch):
    noise = ["항상 허용, 읽기 전용 도구: 모든 도구에 대한 권한",
             "승인 필요, 쓰기/삭제 도구: 모든 도구에 대한 권한",
             "Checking the allowed redirect domains an…", "Checking whether to allow it",
             "Considered the denied list", "허용 목록을 확인함"]
    _fake_uia(monkeypatch, noise)
    assert cp.TextScanner._permission_allow_buttons(172) == []
    real = BUTTONS + ["항상 허용", "Allow once", "Always allow", "Deny", "모든 쿠키 허용"]
    _fake_uia(monkeypatch, noise + real)
    assert cp.TextScanner._permission_allow_buttons(172) == real


def test_dialog_buttons_survive_many_earlier_allow_buttons(monkeypatch):
    """권한 창은 화면 맨 아래 — 앞에 허용 단추 이름이 많아도 잘려 나가지 않는다."""
    _fake_uia(monkeypatch, [f"{i}번 글 허용" for i in range(20)] + BUTTONS)
    assert cp.TextScanner._permission_allow_buttons(172)[-3:] == BUTTONS


def test_thinking_summary_is_not_a_choice_for_stuck_watch():
    """거절 단추가 떠 있어도 생각 요약 단추는 고를 것이 아니다."""
    buttons = ["Checking whether to allow it", "Looked at deny rules", "권한 허용 여부 확인함", "취소"]
    assert sw.strange_buttons(buttons) == ["취소"]
    assert sw.strange_buttons(["Cancel", "Authorize app"]) == ["Cancel", "Authorize app"]


def test_unknown_dialog_second_time_says_waiting_in_side_bar(monkeypatch):
    """처음 보는 단추 이름이라 못 눌러도, 같은 창이 두 번째 걸리면 세로줄에 알린다."""
    now = [1000.0]
    monkeypatch.setattr(fw.time, "time", lambda: now[0])
    text = "Some new question? 거부 이 도메인에서 항상 허용"
    scanner, _logs, pressed = _scanner(monkeypatch, "all", ["거부", "이 도메인에서 항상 허용"])
    assert scanner.try_allow(172, text) is None and pressed == []
    assert fw.active(now[0]) == []
    now[0] += 90
    scanner.try_allow(172, text)
    assert [(x["text"], x["names"]) for x in fw.active(now[0])] == [("허용을 기다림", ["172"])]


def _stuck_manager(tmp_path):
    mgr = cp.Manager.__new__(cp.Manager)
    mgr.windows = {41: {"key": "k", "chat_url": URL}}
    mgr._stuck_watches = {}
    mgr._stuck_seen = sw.SeenKinds()
    mgr._stuck_log_at = {}
    mgr._stuck_path = tmp_path / "stuck_watch.json"
    mgr.is_hard_pause = lambda key: False
    mgr._failure_name = lambda key: "172"
    mgr.notify = lambda *args: None
    mgr.replies = {}
    mgr._write_stuck_report = lambda *args: None
    return mgr


def test_web_fetch_dialog_is_not_a_strange_screen(monkeypatch, tmp_path):
    logs = []
    now = [1000.0]
    fw.reset()
    monkeypatch.setattr(cp.time, "time", lambda: now[0])
    monkeypatch.setattr(cp, "automation_log", lambda *a: logs.append(a))
    mgr = _stuck_manager(tmp_path)
    mgr._watch_sent_window(41, URL)
    for _ in range(3):
        now[0] += 20
        mgr._process_stuck_results({41: {"url": URL, "text": SCREEN, "buttons": ["새 채팅", *BUTTONS],
                                         "chat": {"streaming": True, "messages": []}, "read_at": now[0] - 5}})
    assert logs == []


def test_stalled_window_with_dialog_is_not_called_really_running(monkeypatch):
    logs = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    scanner, _l, _p = _scanner(monkeypatch, "notify", BUTTONS)
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    scanner.try_allow(172, SCREEN)
    logs.clear()
    mgr = cp.Manager.__new__(cp.Manager)
    mgr.windows = {172: {"chat_url": URL}}
    mgr.scanner = scanner
    mgr.replies = {172: {"sig": "same", "status": "답하는 중"}}
    mgr.label = lambda h: "172"
    mgr.update_reply = lambda *a: None
    mgr.dashboard_note = lambda *a: None
    mgr._stall_read_done(172, 20, URL, {"streaming": True, "messages": []})
    assert "정말 도는 중" not in str(logs) and "허용을 기다림" in str(logs)
    # 창을 눌러 주어 권한 창이 사라지면 다시 평소대로
    logs.clear()
    scanner.try_allow(172, "답을 이어 쓰는 중")
    mgr._stall_read_done(172, 20, URL, {"streaming": True, "messages": []})
    assert "정말 도는 중" in str(logs)
