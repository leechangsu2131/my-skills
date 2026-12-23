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

    def __init__(self, element, name: str, control_type: int, type_name: str, url: str = ""):
        self.Element, self.Name = element, name
        self.ControlType, self.ControlTypeName = control_type, type_name
        self.url = url
        self.children: list[FastControl] = []
        self.parent: FastControl | None = None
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
    out: list[FastControl] = []

    def go(element, parent: FastControl | None, depth: int) -> None:
        kids = element.GetCachedChildren() if depth <= max_depth else None
        for i in range(kids.Length if kids else 0):
            e = kids.GetElement(i)
            kind = type_names.get(e.CachedControlType, "")
            url = str(e.GetCachedPropertyValue(VALUE) or "") if kind == "DocumentControl" else ""
            c = FastControl(e, e.CachedName or "", e.CachedControlType, kind, url)
            if parent is not None:
                parent.children.append(c)
                c.parent = parent
            out.append(c)
            go(e, c, depth + 1)
    go(root, None, 1)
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
