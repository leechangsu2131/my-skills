"""창 다루기(맡기기·답 보내기·이름 바꾸기)를 뒤 스레드 하나에서 차례대로 — 그동안 매니저 화면은 살아 있다(ISSUE-244).

- `run(fn)`  화면 스레드에서 부른다. fn 을 '손' 스레드에 맡기고, 끝날 때까지 화면 일을 하며 기다렸다 결과를 돌려준다.
             부르는 쪽은 예전처럼 바로 결과를 쓴다. 손은 하나라서 두 일이 겹쳐도 하나가 끝난 뒤 다음 것이 시작한다.
- `on_ui(fn)` fn 안에서 화면 것(설정 저장·표·체크 상자)을 만질 때. 화면 스레드가 해 주고 결과를 돌려준다.
- `wait_free()` 화면 스레드에서 직접 키를 누르는 옛 자동화가 시작 전에 — 손이 일하는 중이면 끝날 때까지 기다린다.
"""
from __future__ import annotations

import queue
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

ENABLED = True          # 시험은 끄고(그 자리에서 바로 함) test_off_ui.py 만 켠다
BEAT_MS = 25            # 끝났나·부탁이 왔나 보는 간격
QUIT_WAIT_SEC = 90.0    # 매니저가 꺼지는 중이면 화면 일 없이 이만큼까지 기다린다

waited_ms = 0.0         # run·wait_free 가 화면을 살려 둔 채 기다린 시간의 합 — '화면 멈춤'에서 뺀다
last_gap_ms = 0.0       # 마지막 run 동안 화면이 가장 오래 멈춘 시간
last_took_ms = 0.0      # 마지막 run 이 걸린 시간

_asks: "queue.Queue[tuple]" = queue.Queue()
_pool: ThreadPoolExecutor | None = None
_hand_ident: int | None = None
_active: list[Future] = []   # 맡긴 일(끝나고 뒷정리가 남은 것까지) — 화면 스레드에서만 고친다
_depth = 0
_serving = False             # 지금 손의 부탁을 들어주는 중


def _start_hand() -> None:
    """손 스레드가 처음 뜰 때 한 번: 화면 읽기(UIA) 준비 + 메시지 줄 만들기(없으면 창을 앞으로 못 가져온다)."""
    global _hand_ident
    _hand_ident = threading.get_ident()
    try:
        import uiautomation as auto
        auto.InitializeUIAutomationInCurrentThread()
    except Exception:
        pass
    try:
        import win32con
        import win32gui
        win32gui.PeekMessage(0, 0, 0, win32con.PM_NOREMOVE)
    except Exception:
        pass


def _on_main() -> bool:
    return threading.current_thread() is threading.main_thread()


def busy() -> bool:
    """창 다루기를 맡겨 두었나(뒷정리가 끝나기 전까지)."""
    return bool(_active)


def _serve() -> None:
    global _serving
    while True:
        try:
            fn, answer = _asks.get_nowait()
        except queue.Empty:
            return
        before, _serving = _serving, True
        try:
            answer.set_result(fn())
        except BaseException as exc:
            answer.set_exception(exc)
        finally:
            _serving = before


def on_ui(fn):
    """손 스레드에서 부르면 화면 스레드가 fn() 을 하고 결과를 돌려준다. 다른 데서 부르면 그 자리에서 바로."""
    if threading.get_ident() != _hand_ident:
        return fn()
    answer: Future = Future()
    _asks.put((fn, answer))
    return answer.result(timeout=QUIT_WAIT_SEC)   # 꺼지는 중이면 해 줄 화면이 없다 — 손 스레드가 영영 남지 않게


def _wait(done) -> float:
    """done() 이 참일 때까지 화면 일을 하며 기다린다. 화면이 가장 오래 멈춘 시간(ms)을 돌려준다."""
    global waited_ms, _depth
    started = last = time.perf_counter()
    gap = 0.0
    loop = QEventLoop()
    timer = QTimer()

    def beat() -> None:
        nonlocal last, gap
        now = time.perf_counter()
        gap, last = max(gap, (now - last) * 1000.0 - BEAT_MS), now
        _serve()
        if done():
            loop.quit()
    timer.timeout.connect(beat)
    timer.start(BEAT_MS)
    _depth += 1
    while not done():
        before = time.perf_counter()
        loop.exec()
        if not done() and time.perf_counter() - before < 0.005:   # 매니저가 꺼지는 중 — 이벤트 줄이 바로 끝난다
            _serve()
            if time.perf_counter() - started > QUIT_WAIT_SEC:
                break
            time.sleep(0.02)
    timer.stop()
    _depth -= 1
    if not _depth:   # 겹쳐 기다린 것은 바깥 것 한 번만 센다
        waited_ms += (time.perf_counter() - started) * 1000.0
    return max(gap, 0.0)


def run(fn):
    """fn() 을 손 스레드에서 하고 결과를 돌려준다(오류도 그대로). 기다리는 동안 화면은 살아 있다."""
    global _pool, last_gap_ms, last_took_ms
    if not ENABLED or not _on_main() or QCoreApplication.instance() is None or _serving:
        return fn()
    if _pool is None:
        _pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hands", initializer=_start_hand)
    started = time.perf_counter()
    last_gap_ms = last_took_ms = 0.0
    job = _pool.submit(fn)
    _active.append(job)
    try:
        gap = _wait(job.done)
        last_gap_ms, last_took_ms = gap, (time.perf_counter() - started) * 1000.0
        return job.result(timeout=0)
    finally:
        _active.remove(job)


def wait_free() -> None:
    """화면 스레드에서 직접 창을 다루기 전에 — 손이 하던 일이 끝나길 기다린다. 손 스레드·부탁 안에서는 그냥 지나간다."""
    if _active and _on_main() and not _serving and not all(job.done() for job in _active):
        _wait(lambda: all(job.done() for job in _active))
