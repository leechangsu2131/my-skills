"""대리 확인 창을 뒤에 두기(ISSUE-062) — 창은 대역으로만."""
import contextlib

import look as lk
import quiet_window as qw

MINE, OTHER = 900, 100   # 9222 Chrome · 선생님 Chrome 의 프로세스 번호


class FakeWin:
    def __init__(self, front=1):
        self.pids = {1: 50, 2: OTHER, 3: MINE}   # 1 한글 · 2 선생님 Chrome · 3 이미 있던 9222 창(나이스)
        self.chrome = {2, 3}
        self.now_front, self.back, self.brought, self.click = front, [], [], False

    def pid(self, h): return self.pids[h]
    def windows(self): return set(self.chrome)
    def front(self): return self.now_front
    def to_back(self, h): self.back.append(h)

    def bring(self, h):
        self.brought.append(h)
        self.now_front = h

    def picked(self):
        was, self.click = self.click, False
        return was

    def opens(self, h, pid):
        self.pids[h] = pid
        self.chrome.add(h)
        self.now_front = h


def test_new_window_goes_behind_and_work_window_returns():
    w = FakeWin(front=1)
    k = qw.Keeper(w, lambda: MINE)
    k.tick(0)
    w.opens(10, MINE)
    k.tick(1)
    assert 10 in w.back and w.now_front == 1 and w.brought == [1]


def test_teacher_windows_and_existing_9222_window_are_untouched():
    w = FakeWin(front=1)
    k = qw.Keeper(w, lambda: MINE)
    w.opens(11, OTHER)      # 그사이 선생님이 새 Chrome 창을 엶
    k.tick(1)
    w.now_front = 3         # 나이스 창을 보러 감
    k.tick(2)
    assert w.back == [] and w.brought == [] and w.now_front == 3


def test_returns_to_the_window_teacher_moved_to():
    w = FakeWin(front=1)
    k = qw.Keeper(w, lambda: MINE)
    w.now_front = 2
    k.tick(1)
    w.opens(10, MINE)
    k.tick(2)
    assert w.brought == [2]


def test_window_teacher_picked_stays():
    w = FakeWin(front=1)
    k = qw.Keeper(w, lambda: MINE)
    w.opens(10, MINE)
    k.tick(1)
    w.now_front, w.click = 10, True
    k.tick(2)
    k.tick(3)
    assert w.now_front == 10 and w.brought == [1]


def test_does_not_fight_forever_and_unknown_pid_touches_nothing():
    w = FakeWin(front=1)
    k = qw.Keeper(w, lambda: MINE)
    w.opens(10, MINE)
    for i in range(6):
        w.now_front = 10
        k.tick(i)
    assert len(w.brought) == qw.MAX_RETURN
    w = FakeWin(front=1)
    k = qw.Keeper(w, lambda: 0)
    w.opens(10, MINE)
    k.tick(1)
    assert w.back == [] and w.brought == []


def test_late_window_is_caught_after_block_and_errors_do_not_leak():
    import threading
    w = FakeWin(front=1)
    with qw.quiet_windows(lambda: MINE, win=w, settle=0.2):
        threading.Timer(0.1, lambda: w.opens(10, MINE)).start()   # 다 됐다고 한 뒤에 창이 뜸
    assert 10 in w.back and w.now_front == 1
    broken = FakeWin()
    broken.windows = lambda: (_ for _ in ()).throw(OSError("x"))
    with qw.quiet_windows(lambda: MINE, win=broken) as k:
        assert k is None


def test_look_opens_both_ways_quietly(monkeypatch, tmp_path):
    """꺼진 9222 켜기·없는 프로필 창 열기 둘 다 뒤에서 — 그 Chrome 의 번호로."""
    pids = []

    @contextlib.contextmanager
    def quiet(pid_of):
        yield
        pids.append(pid_of())
    monkeypatch.setattr(lk, "quiet_windows", quiet)
    monkeypatch.setattr(lk.time, "sleep", lambda s: None)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    urls = []

    class P:
        pid = 77

        def __init__(self, args, **kw): urls.append(args[-1])
    monkeypatch.setattr(lk.subprocess, "Popen", P)
    ups = iter([False, True])
    monkeypatch.setattr(lk, "chrome_up", lambda http=lk.CDP_HTTP: next(ups))
    assert lk.start_9222() and pids == [77]
    monkeypatch.setattr(lk, "browser_call", lambda *a, **k: {"processInfo": [{"type": "GPU", "id": 5}, {"type": "browser", "id": 88}]})

    class R:
        def read(self): return ('[{"id": "T1", "url": "%s"}]' % urls[-1]).encode()
    monkeypatch.setattr(lk.urllib.request, "urlopen", lambda *a, **k: R())
    assert lk.open_in_profile(tmp_path, "Profile 3", "https://x.test/a") == "T1" and pids == [77, 88]
