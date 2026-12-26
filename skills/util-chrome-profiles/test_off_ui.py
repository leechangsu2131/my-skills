"""창 다루기를 뒤 스레드에서 — 맡기는 동안 매니저 화면이 멈추지 않는다(ISSUE-244)."""
import threading
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402

import chrome_profiles as cp  # noqa: E402
import off_ui  # noqa: E402
from conftest import drop_leftover_windows  # noqa: E402

URL = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"


@pytest.fixture(autouse=True, scope="module")
def _alone():
    drop_leftover_windows()


@pytest.fixture(autouse=True)
def _app(qapp):
    yield
    assert not off_ui.busy()


def spin(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def test_screen_stays_alive_and_result_comes_back():
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(threading.current_thread() is threading.main_thread()))
    timer.start(20)
    where = []

    def slow():
        where.append(threading.current_thread() is threading.main_thread())
        time.sleep(0.6)
        return "끝"
    before = off_ui.waited_ms
    assert off_ui.run(slow) == "끝"
    timer.stop()
    assert where == [False] and len(ticks) >= 10 and all(ticks)
    assert off_ui.last_took_ms >= 600 and off_ui.last_gap_ms < 300
    assert off_ui.waited_ms - before >= 500


def test_error_is_raised_in_caller():
    with pytest.raises(ValueError):
        off_ui.run(lambda: int("x"))


def test_on_ui_runs_on_main_thread_and_returns():
    def work():
        return off_ui.on_ui(lambda: threading.current_thread() is threading.main_thread())
    assert off_ui.run(work) is True
    with pytest.raises(KeyError):
        off_ui.run(lambda: off_ui.on_ui(lambda: {}["없음"]))
    assert off_ui.on_ui(lambda: 3) == 3   # 화면 스레드에서 부르면 그 자리에서


def test_two_jobs_never_overlap():
    log = []

    def job(name):
        log.append(f"{name} 시작")
        time.sleep(0.2)
        log.append(f"{name} 끝")
        return name
    second = []
    QTimer.singleShot(50, lambda: second.append(off_ui.run(lambda: job("둘"))))
    assert off_ui.run(lambda: job("하나")) == "하나"
    assert second == ["둘"]
    assert log == ["하나 시작", "하나 끝", "둘 시작", "둘 끝"]


def test_old_automation_waits_for_the_hand():
    seen, state = [], {"working": False}

    def job():
        state["working"] = True
        time.sleep(0.3)
        state["working"] = False

    def old_way():
        off_ui.wait_free()
        seen.append(state["working"])
    QTimer.singleShot(50, old_way)
    off_ui.run(job)
    assert seen == [False]


def fake_windows(monkeypatch, spent=0.5):
    """진짜 창·키보드·클립보드 대신: 앞 창과 클립보드를 흉내 낸다."""
    state = {"front": 9, "clip": "선생님 것", "typed": [], "threads": set()}

    def type_and_send(hwnd, control, text, send=True, files=None):
        state["threads"].add(threading.current_thread() is threading.main_thread())
        state["front"], state["clip"] = hwnd, text
        time.sleep(spent)
        state["typed"].append((hwnd, text))
        return True
    monkeypatch.setattr(cp, "type_and_send", type_and_send)
    monkeypatch.setattr(cp, "find_input", lambda hwnd: ("칸",))
    monkeypatch.setattr(cp, "dismiss_popups", lambda hwnd: [])
    monkeypatch.setattr(cp, "is_streaming", lambda hwnd: False)
    monkeypatch.setattr(cp, "page_url", lambda hwnd: URL)
    monkeypatch.setattr(cp, "win_title", lambda hwnd: "")
    monkeypatch.setattr(cp, "activate", lambda hwnd: state.update(front=hwnd) or True)
    monkeypatch.setattr(cp, "keep_foreground", lambda hwnd: state.update(front=hwnd))
    monkeypatch.setattr(cp, "get_clipboard", lambda: state["clip"])
    monkeypatch.setattr(cp, "set_clipboard", lambda text: state.update(clip=text))
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: state["front"])
    return state


@pytest.fixture
def mgr(monkeypatch):
    monkeypatch.setattr(cp, "enum_browser_windows", lambda: [], raising=False)
    m = cp.Manager.__new__(cp.Manager)
    notes = []
    m.__dict__.update(windows={1: {"key": "가", "chat_url": URL}, 2: {"key": "나", "chat_url": URL}}, notes=notes,
                      pending_assign={}, _goto_job=None)
    monkeypatch.setattr(cp.Manager, "label", lambda self, h: f"계정{h}")
    monkeypatch.setattr(cp.Manager, "dashboard_note", lambda self, h, text, done=True: notes.append(text))
    monkeypatch.setattr(cp.Manager, "notify", lambda self, *a, **k: None)
    for name in ("set_work_chat", "_watch_sent_window", "mark_chat_active_for_title"):
        monkeypatch.setattr(cp.Manager, name, lambda self, *a, **k: None)
    return m


def test_reply_keeps_screen_alive_and_restores(monkeypatch, mgr):
    state = fake_windows(monkeypatch)
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(mgr.hands_busy()))
    timer.start(20)
    assert mgr.reply_from_dashboard(1, "답", URL) is True
    timer.stop()
    assert state["typed"] == [(1, "답")] and state["threads"] == {False}
    assert len(ticks) >= 10 and all(ticks)   # 도는 동안 다른 창 일은 '바쁨'으로 본다
    assert state["clip"] == "선생님 것" and state["front"] == 9 and not mgr.hands_busy()


def test_assign_keeps_screen_alive_and_result_is_ready(monkeypatch, mgr):
    state = fake_windows(monkeypatch)
    monkeypatch.setattr(cp.Manager, "reach_project", lambda self, *a, **k: ("https://claude.ai/project/p1", ""))
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda no, text, **k: signals.append((no, text)))
    monkeypatch.setattr(time, "sleep", time.sleep)
    state_ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: state_ticks.append(1))
    timer.start(20)
    fake = cp.type_and_send
    monkeypatch.setattr(cp, "type_and_send", lambda *a, **k: (time.sleep(0.7), fake(*a, **k))[1])
    mgr.run_assign(1, "묶음", "일", "제목", "첫 글", True, project="프로젝트", quiet=True, retry=True)
    timer.stop()
    assert mgr._last_assign_ok is True and mgr.pending_assign[1]["title"] == "제목"
    assert len(state_ticks) >= 20 and state["clip"] == "선생님 것" and state["front"] == 9
    ours = [text for no, text in signals if no == 244]   # 그 사이 다른 신호(모아 저장 201)가 먼저 올 수 있다
    assert ours and "맡기는 동안 화면 안 멈춤" in ours[0]


def test_second_window_waits_while_first_is_typing(monkeypatch, mgr):
    """보내는 동안 다른 창 차례가 오면 끼어들지 않고 끝난 뒤에 한다 — 두 창이 서로 앞으로 오면 글이 엉뚱한 데로 간다."""
    state = fake_windows(monkeypatch, spent=1.2)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 999.0)
    done = []
    QTimer.singleShot(50, lambda: mgr.when_idle(2, lambda: done.append(list(state["typed"]))))
    mgr.reply_from_dashboard(1, "답", URL)
    assert done == [] or done == [[(1, "답")]]
    until = time.monotonic() + 4
    while not done and time.monotonic() < until:
        spin(50)
    assert done == [[(1, "답")]]


def test_queues_wait_while_hand_is_busy(monkeypatch, mgr):
    touched = []
    monkeypatch.setattr(cp.Manager, "_check_resume_reply_watch", lambda self, now: touched.append("이어서"))
    mgr._resume_reply_watch = {"가": 1}
    mgr._resume_typing_queue, mgr._resume_typing_active, mgr.pending_continue = [], None, {}

    def tick():
        mgr.resume_tick()
        mgr._pump_send_queue()
        mgr._on_clipboard_copied()
    mgr.send_queue = SimpleNamespace(expire=lambda now: touched.append("답 줄"))
    QTimer.singleShot(50, tick)
    off_ui.run(lambda: time.sleep(0.3))
    assert touched == []


def test_close_waits_until_message_is_sent(monkeypatch, mgr):
    events = []

    class Event:
        def ignore(self):
            events.append("미룸")
    monkeypatch.setattr(cp.Manager, "_mark_user_close", lambda self: events.append("닫음"))
    monkeypatch.setattr(cp, "QTimer", SimpleNamespace(singleShot=lambda *a: events.append("다시")))
    QTimer.singleShot(50, lambda: cp.Manager.closeEvent(mgr, Event()))
    off_ui.run(lambda: time.sleep(0.3))
    assert events == ["미룸", "다시"]


def test_waiting_time_is_not_counted_as_freeze(monkeypatch, mgr):
    logs = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    mgr.timed("맡기기", lambda: off_ui.run(lambda: time.sleep(0.5)))
    assert logs == []
    mgr.timed("진짜 멈춤", lambda: time.sleep(0.2))
    assert logs and "진짜 멈춤" in logs[0][1][0]
