"""ISSUE-235 청소는 화면 스레드에서만."""
import gc
import threading

import main_gc


def test_background_threads_no_longer_collect():
    was = gc.isenabled()
    where = []

    def seen(phase, _info):
        if phase == "start":
            where.append(threading.current_thread())

    worker = main_gc.MainThreadGc(lambda: 0.0)
    try:
        worker.start()
        gc.callbacks.append(seen)
        t = threading.Thread(target=lambda: [[] for _ in range(1)] and [{"a": []} for _ in range(50_000)])
        t.start()
        t.join()
        assert where == []
        keep = [[] for _ in range(5_000)]
        assert worker.tick() in (0, 1) and where == [threading.current_thread()] and keep
    finally:
        gc.callbacks.remove(seen)
        (gc.enable if was else gc.disable)()


def test_full_collect_waits_for_idle_but_not_forever(monkeypatch):
    clock, idle, ran = [0.0], [0.0], []
    monkeypatch.setattr(main_gc.gc, "collect", ran.append)
    monkeypatch.setattr(main_gc.gc, "get_count", lambda: (0, 0, 0))
    worker = main_gc.MainThreadGc(lambda: idle[0], now=lambda: clock[0])
    clock[0] = 61
    assert worker.tick() is None
    idle[0] = 6
    assert worker.tick() == 2
    idle[0], clock[0] = 0, 61 + main_gc.FULL_MAX_SEC
    assert worker.tick() == 2 and ran == [2, 2]
