import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import ctypes
from PySide6.QtWidgets import QApplication
from side_bar import AppBar, card_line, visible_todos, appbar_width, SideBar


def test_card_line_kinds_and_priority():
    assert card_line({"kind": "ask", "name": "소연", "chat_title": "일"})["icon"] == "❓"
    assert card_line({"kind": "ask"})["color"] == "#e6a23c"
    assert card_line({"kind": "run", "commands": [{"cmd": "x"}], "name": "소연"})["icon"] == "⌨"
    assert card_line({"kind": "run", "commands": [{"cmd": "x"}]})["color"] == "#b48ead"
    assert card_line({"kind": "stopped", "pause": "09:20 풀림"})["color"] == "#89939e"
    assert card_line({"kind": "run", "work": {"next": "PR 검토"}})["icon"] == "🔍"
    assert card_line({"kind": "run", "work": {"next": "PR 검토"}})["color"] == "#d08770"
    assert card_line({"kind": "run"})["icon"] == "✍"
    assert card_line({"kind": "run"})["color"] == "#5e9de6"
    assert card_line({"kind": "done"})["icon"] == "✅"
    assert card_line({"kind": "done"})["color"] == "#63b883"
    assert card_line({"kind": "idle"})["icon"] == "💤"
    assert card_line({"kind": "idle"})["color"] == "#76808b"
    line = card_line({"kind": "ask", "worker": "소연", "chat_title": "3D 공작소 고치기"})
    assert line["text"].startswith("❓ 소연 · 3D") and "답변 필요" in line["tooltip"]   # 아이콘이 앞(좁은 띠에서 안 잘림)


def test_width_and_todo_limit():
    assert appbar_width(False) == 240
    assert appbar_width(True) == 52
    rows, more = visible_todos({"todo": [{"text": str(i)} for i in range(9)]})
    assert len(rows) == 6 and more == 3


def test_appbar_new_setpos_remove_order_and_close():
    calls = []
    # API mock records message order; the class owns APPBARDATA construction.
    bar = AppBar(123, api=lambda msg, ptr: calls.append(msg) or 1)
    bar.register(240, 900)
    bar.remove()
    assert calls == [0, 2, 3, 1]
    calls.clear()
    bar.register(52, 800)
    bar.remove()
    assert calls == [0, 2, 3, 1]


def test_sidebar_close_removes_appbar(qapp):
    app = qapp
    class M:
        ROLE = 32
        def dashboard_state(self): return {"groups": [], "todos": []}
        def side_bar_activate(self, item): pass
        def open_dashboard(self): pass
        def profile_items(self): return []
    bar = SideBar(M())
    calls = []
    bar.appbar.api = lambda msg, ptr: calls.append(msg) or 1
    bar.show(); app.processEvents(); bar.close(); app.processEvents()
    assert calls[-1] == 1
