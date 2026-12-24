"""ISSUE-209 — 가려진 창을 앞으로 꺼내지 않고 그리게 하기. 창 조작은 대역(실제 크롬 확인은 이슈에 적음)."""
import pytest

pytest.importorskip("win32gui")
import quiet_view as qv  # noqa: E402

TOP = 0x8


class Desk:
    """창 순서(앞 → 뒤)와 늘 맨 위 표시만 흉내 낸다."""
    def __init__(self, order, front, top=()):
        self.order, self.front, self.top = list(order), front, set(top)
        self.cut, self.props, self.log, self.owner = set(), set(), [], {}

    def place(self, hwnd, after, *_a):
        self.log.append(("place", hwnd, after))
        self.order.remove(hwnd)
        n = sum(1 for h in self.order if h in self.top)
        if after == -1:
            self.top.add(hwnd); self.order.insert(0, hwnd)
        elif after == -2:
            self.top.discard(hwnd); self.order.insert(sum(1 for h in self.order if h in self.top), hwnd)
        elif after == 1:
            self.order.append(hwnd)
        else:
            assert after not in self.top, "늘 맨 위인 창 뒤에 넣으면 이 창도 맨 위가 된다"
            self.order.insert(self.order.index(after) + 1, hwnd)
        assert n >= 0

    def region(self, hwnd, rgn, _redraw):
        self.log.append(("cut" if rgn else "whole", hwnd))
        (self.cut.add if rgn else self.cut.discard)(hwnd)
        return 1


@pytest.fixture
def desk(monkeypatch):
    d = Desk([90, 11, 12, 22, 13], front=11, top=[90])   # 90 = 세로줄, 22 = 가려진 크롬
    monkeypatch.setattr(qv, "_shown", {})
    g = qv.win32gui
    for name, fn in {
        "IsWindow": lambda h: h in d.order, "IsIconic": lambda h: False, "IsWindowVisible": lambda h: True,
        "GetForegroundWindow": lambda: d.front, "GetWindowLong": lambda h, _i: TOP if h in d.top else 0,
        "GetWindow": lambda h, c: (d.owner.get(h, 0) if c == qv.win32con.GW_OWNER
                                   else d.order[d.order.index(h) - 1] if d.order.index(h) else 0),
        "EnumWindows": lambda cb, x: [cb(h, x) for h in list(d.order)],
        "GetWindowRect": lambda h: (-8, -8, 1928, 1040),
        "SetWindowPos": d.place, "SetWindowRgn": d.region, "CreateRectRgnIndirect": lambda r: r,
    }.items():
        monkeypatch.setattr(g, name, fn)

    monkeypatch.setattr(qv.win32api, "MonitorFromWindow", lambda h, _f: 1)
    monkeypatch.setattr(qv.win32api, "GetMonitorInfo", lambda m: {"Monitor": (0, 0, 1920, 1080)})

    class User:
        SetPropW = staticmethod(lambda h, p, v: d.props.add(h) or 1)
        GetPropW = staticmethod(lambda h, p: 1 if h in d.props else None)
        RemovePropW = staticmethod(lambda h, p: d.props.discard(h))
        SetWindowRgn = staticmethod(d.region)
        GetWindowRgnBox = staticmethod(lambda h, box: 1 if h in d.cut else 0)
    monkeypatch.setattr(qv, "_user32", User)
    monkeypatch.setattr(qv.time, "sleep", lambda s: None)
    return d


def test_show_and_hide_put_window_back_exactly(desk):
    before = list(desk.order)
    assert qv.show(22) and desk.order[0] == 22 and desk.cut == {22}
    assert [x[0] for x in desk.log] == ["cut", "place"]   # 자른 뒤에 올려야 번쩍이지 않는다
    qv.hide(22)
    assert desk.order == before and desk.cut == set() and desk.props == set() and desk.top == {90}
    assert desk.log[-1][0] == "whole"   # 자리로 돌아간 뒤에 모양을 되돌린다


def test_person_picks_window_while_reading(desk):
    """그리는 사이 선생님이 그 창을 고르면 바로 다 보이고 앞에 남는다."""
    def reader():
        assert desk.cut == set()
        return "글"
    real_show = qv.show
    qv_show = lambda h: real_show(h) and (setattr(desk, "front", 22) or True)   # noqa: E731
    qv.show, keep = qv_show, qv.show
    try:
        assert qv.read(22, reader, bool) == "글"
    finally:
        qv.show = keep
    assert desk.order[:2] == [90, 22] and desk.cut == set()


def test_read_restores_even_on_error(desk):
    before = list(desk.order)
    with pytest.raises(RuntimeError):
        qv.read(22, lambda: (_ for _ in ()).throw(RuntimeError()), bool)
    assert desk.order == before and desk.cut == set()


def test_failed_raise_leaves_window_whole(desk, monkeypatch):
    def place(hwnd, after, *a):
        if after == -1:
            raise OSError
        desk.place(hwnd, after)
    monkeypatch.setattr(qv.win32gui, "SetWindowPos", place)
    assert qv.show(22) is False
    assert desk.cut == set() and desk.props == set()


def test_front_window_is_not_touched(desk):
    assert qv.show(11) and desk.log == []
    qv.hide(11)
    assert desk.log == []


def test_sweep_restores_window_left_by_dead_manager(desk):
    qv.show(22)
    qv._shown.clear()   # 매니저가 꺼졌다 켜짐
    assert qv.sweep([11, 22]) == [22]
    assert desk.cut == set() and 22 not in desk.top and desk.props == set()


def test_dot_is_one_pixel_inside_screen(desk):
    """최대화한 창은 -8 에서 시작한다 — 화면 밖 조각은 Chrome 이 안 그릴 때가 있었다(12-24 실측)."""
    assert qv._dot(22) == (308, 8, 309, 9)


def test_window_with_visible_popup_is_left_alone(desk):
    """복원·번역 말풍선은 창과 함께 올라와 선생님 화면에 보인다."""
    desk.order.insert(3, 23)
    desk.owner[23] = 22
    assert qv.show(22) is False and desk.log == []


def test_read_raises_once_more_for_first_time(desk):
    """창마다 첫 번째는 한 번 더 올려야 Chrome 이 그린다(12-24 새 Chrome 으로 확인)."""
    before = list(desk.order)
    qv.read(22, lambda: "글", bool)
    assert [a for op, h, *a in desk.log if op == "place"].count([-1]) == 2
    assert desk.order == before and desk.cut == set()
