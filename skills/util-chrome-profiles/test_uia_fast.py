"""한 번에 읽기 시험 (ISSUE-200) — 실제 창 없이 가짜 나무로."""
import uia_fast as uf

TYPES = {1: "PaneControl", 2: "ButtonControl", 3: "DocumentControl"}


class Kids:
    def __init__(self, items): self.items, self.Length = items, len(items)
    def GetElement(self, i): return self.items[i]


class El:
    def __init__(self, name, kind, kids=(), value=None):
        self.CachedName, self.CachedControlType, self._kids, self._value = name, kind, list(kids), value
    def GetCachedChildren(self): return Kids(self._kids) if self._kids else None
    def GetCachedPropertyValue(self, _p): return self._value


def test_collect_keeps_order_names_urls_and_children():
    root = El("창", 1, [El("띠", 1, [El("새 탭", 2)]), El("페이지", 3, [El(None, 2), El("추가", 2)], "https://claude.ai/new")])
    got = uf.collect(root, TYPES)
    assert [c.Name for c in got] == ["띠", "새 탭", "페이지", "", "추가"]
    assert [c.Name for c in got if c.is_top] == ["띠", "페이지"]
    assert got[2].url == "https://claude.ai/new" and got[1].ControlTypeName == "ButtonControl"
    assert [c.Name for c in got[2].GetChildren()] == ["", "추가"]
    assert [c.Name for c in uf.collect(root, TYPES, max_depth=1)] == ["띠", "페이지"]


def test_actions_go_to_the_real_control(monkeypatch):
    import sys, types
    made = []

    class Real:
        def GetPattern(self, x): return ("pattern", x)
    fake = types.SimpleNamespace(Control=types.SimpleNamespace(
        CreateControlFromElement=lambda e: made.append(e) or Real()))
    monkeypatch.setitem(sys.modules, "uiautomation", fake)
    c = uf.collect(El("창", 1, [El("추가", 2)]), TYPES)[0]
    assert c.Name == "추가" and made == []   # 이름을 보는 것은 묻지 않음
    assert c.GetPattern(7) == ("pattern", 7) and c.GetPattern(8) == ("pattern", 8)
    assert len(made) == 1


def test_controls_are_freed_at_once_without_gc():
    """고리가 남으면 청소가 치울 때 화면이 멈춘다(ISSUE-236) — 다 쓰면 그 자리에서 사라져야 한다."""
    import gc, weakref
    was = gc.isenabled()
    gc.disable()
    try:
        got = uf.collect(El("창", 1, [El("띠", 1, [El("새 탭", 2)]), El("페이지", 3)]), TYPES)
        refs = [weakref.ref(c) for c in got]
        del got
        assert [r() for r in refs] == [None] * 3
    finally:
        if was:
            gc.enable()
