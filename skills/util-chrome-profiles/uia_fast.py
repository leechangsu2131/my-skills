"""브라우저 창의 컨트롤을 한 번에 읽기 (ISSUE-200 — 계정 설정 자동화가 느리던 것).

uiautomation 의 WalkControl 은 컨트롤마다, 이름을 볼 때마다 다른 프로세스에 묻는다(527개 창에서 읽기 1~2초 +
단추 찾기 한 번에 0.3초). 여기서는 이름·종류·주소를 나무째 한 번에 받아(0.13초) 들고 있는다.
누르기·글 넣기처럼 실제로 만지는 일은 그때 진짜 컨트롤로 넘긴다.
"""
from __future__ import annotations

NAME, CONTROL_TYPE, VALUE = 30005, 30003, 30045
SUBTREE = 7
MAX_DEPTH = 40


class FastControl:
    """읽은 순간의 Name·ControlType 을 들고 있는 컨트롤. 그 밖은 진짜 uiautomation 컨트롤에 맡긴다."""

    def __init__(self, element, name: str, control_type: int, type_name: str, url: str = "",
                 is_top: bool = True):
        self.Element, self.Name = element, name
        self.ControlType, self.ControlTypeName = control_type, type_name
        self.url = url
        self.children: list[FastControl] = []
        self.is_top = is_top   # 창 바로 아래인가. 부모를 들고 있으면 고리가 된다
        self._real = None

    def GetChildren(self) -> list["FastControl"]:
        return list(self.children)

    def __getattr__(self, attr):   # 위에 없는 것만 옴: GetPattern·Click·BoundingRectangle …
        if attr.startswith("__"):
            raise AttributeError(attr)
        if self.__dict__.get("_real") is None:
            import uiautomation as auto
            self._real = auto.Control.CreateControlFromElement(self.Element)
        return getattr(self._real, attr)


def read_controls(window, max_depth: int = MAX_DEPTH) -> list[FastControl]:
    """창 하나의 모든 컨트롤(위→아래 순, WalkControl 과 같은 순서·개수). 읽는 사이 바뀌면 COMError 를 그대로 낸다."""
    import uiautomation as auto
    client = auto.uiautomation._AutomationClient.instance().IUIAutomation
    req = client.CreateCacheRequest()
    for prop in (NAME, CONTROL_TYPE, VALUE):
        req.AddProperty(prop)
    req.TreeFilter, req.TreeScope = client.RawViewCondition, SUBTREE
    return collect(window.Element.BuildUpdatedCache(req), auto.ControlTypeNames, max_depth)


def collect(root, type_names: dict, max_depth: int = MAX_DEPTH) -> list[FastControl]:
    """서로 붙잡는 고리(자기를 부르는 안쪽 함수·부모 연결)를 만들지 않는다 — 고리가 있으면 창 하나에 천 개가 넘는 요소가
    청소 때까지 남아, 화면 스레드가 한꺼번에 놓아주느라 0.1~0.6초 멈췄다(ISSUE-236)."""
    out: list[FastControl] = []

    def children(element, depth: int):
        kids = element.GetCachedChildren() if depth <= max_depth else None
        return (kids.GetElement(i) for i in range(kids.Length if kids else 0))

    stack = [(None, children(root, 1), 1)]   # (부모, 남은 자식들, 깊이)
    while stack:
        parent, rest, depth = stack[-1]
        e = next(rest, None)
        if e is None:
            stack.pop()
            continue
        kind = type_names.get(e.CachedControlType, "")
        url = str(e.GetCachedPropertyValue(VALUE) or "") if kind == "DocumentControl" else ""
        c = FastControl(e, e.CachedName or "", e.CachedControlType, kind, url, is_top=parent is None)
        if parent is not None:
            parent.children.append(c)
        out.append(c)
        stack.append((c, children(e, depth + 1), depth + 1))
    return out


def chrome_windows(match) -> list:
    """보이는 Chrome·Edge 창 가운데 match(hwnd) 인 것(앞에 있는 것부터). 바탕화면 전체를 훑지 않는다."""
    import uiautomation as auto
    import win32gui
    hwnds: list[int] = []

    def each(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and win32gui.GetClassName(hwnd).startswith("Chrome_WidgetWin"):
            hwnds.append(hwnd)
        return True
    win32gui.EnumWindows(each, None)
    found = []
    for hwnd in hwnds:
        try:   # 읽는 사이 닫힌 창은 건너뜀
            if match(hwnd) and (w := auto.ControlFromHandle(hwnd)):
                found.append(w)
        except Exception:
            continue
    return found
