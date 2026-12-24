"""ISSUE-159: 직접 연 창이 새 탭으로 떴는데 되살아난 Claude 탭이 있으면 그 탭을 보인다."""
import chrome_profiles as cp


class _Tab:
    def __init__(self):
        self.picked = 0

    def GetSelectionItemPattern(self):
        return self

    def Select(self):
        self.picked += 1


def _tabs(monkeypatch, *names, selected=-1, url=""):
    tabs = [{"name": n, "selected": False, "control": _Tab()} for n in names]
    if tabs:
        tabs[selected]["selected"] = True
    monkeypatch.setattr(cp, "browser_tabs", lambda _h: tabs)
    monkeypatch.setattr(cp, "page_url", lambda _h: url)
    return tabs


def test_blank_tab_gives_way_to_restored_claude_tab(monkeypatch):
    tabs = _tabs(monkeypatch, "과제 - Claude", "정리 - Claude", "새 탭")
    assert cp.leave_blank_tab(1) is True
    assert [t["control"].picked for t in tabs] == [0, 1, 0]


def test_leaves_other_cases_alone(monkeypatch):
    tabs = _tabs(monkeypatch, "과제 - Claude", "나이스")
    assert cp.leave_blank_tab(1) is False                      # 새 탭이 아님
    tabs += _tabs(monkeypatch, "과제 - Claude", "새 탭", url="네이버 날씨")
    assert cp.leave_blank_tab(1) is False                      # 주소를 치는 중
    tabs += _tabs(monkeypatch, "새 탭")
    assert cp.leave_blank_tab(1) is None                       # 아직 되살아나지 않음
    assert all(t["control"].picked == 0 for t in tabs)
    _tabs(monkeypatch)
    assert cp.leave_blank_tab(1) is None


def test_watch_looks_only_at_the_new_window_and_stops(monkeypatch):
    mgr = cp.Manager.__new__(cp.Manager)
    mgr.windows = {11: {"key": "a"}}
    mgr.label = lambda h: f"{h} (mail)"
    timers, seen, signals = [], [], []
    answers = iter([None, True])
    monkeypatch.setattr(cp.QTimer, "singleShot", lambda _ms, fn: timers.append(fn))
    monkeypatch.setattr(cp, "leave_blank_tab", lambda h: seen.append(h) or next(answers))
    monkeypatch.setattr(cp, "confirm_signal", lambda *a, **_kw: signals.append(a))
    mgr._watch_blank_tab("a", {11})
    timers.pop()()                       # 새 창이 아직 없음
    assert seen == [] and len(timers) == 1
    mgr.windows[22] = {"key": "a"}
    timers.pop()()
    timers.pop()()
    assert seen == [22, 22] and signals[0][0] == 159 and timers == []
    mgr._watch_blank_tab("b", set())     # 끝내 안 뜨면 정한 횟수에서 멈춤
    for count in range(1, 20):
        if not timers:
            break
        timers.pop()()
    assert count == len(mgr.BLANK_TAB_CHECKS) + 1
