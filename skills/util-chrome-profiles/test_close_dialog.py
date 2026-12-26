"""일 안 하는 창을 골라 닫는 묻는 창(ISSUE-257)."""
from PySide6.QtCore import Qt

import close_dialog as cd
from test_chrome_profiles_ui import qapp  # noqa: F401

ROWS = [(1, "가", False, "일하는 중"), (2, "나", False, "하실 일: 서명"), (3, "다", True, "끝남"),
        (4, "라", False, "방금 멈춤"), (5, "마", True, "빈 새 대화"), (6, "바", False, "쓰던 글 있음"),
        (7, "사", False, "못 읽음"), (8, "아", False, "오래된 물음: 어느 쪽")]


def test_initial_order_checks_and_locked(qapp):  # noqa: F811
    box = cd.CloseDialog(None, ROWS, 8)
    assert [i.data(cd.HWND) for i in box._items()] == [3, 5, 2, 8, 1, 4, 6, 7]
    assert box.picked() == [3, 5] and box.ok_btn.text() == "2개 닫기" and box.ok_btn.isDefault()
    locked = [i.data(cd.HWND) for i in box._items() if not i.flags() & Qt.ItemFlag.ItemIsUserCheckable]
    assert locked == [1, 6, 7]


def test_check_asks_updates_count(qapp):  # noqa: F811
    box = cd.CloseDialog(None, ROWS, 8)
    box.ask_btn.click()
    assert sorted(box.picked()) == [2, 3, 5, 8] and box.ok_btn.text() == "4개 닫기"
    for item in box._items():
        if item.data(cd.HWND) in (2, 3, 5, 8):
            item.setCheckState(Qt.CheckState.Unchecked)
    assert box.ok_btn.text() == "0개 닫기" and not box.ok_btn.isEnabled()


def test_buttons_choose(qapp):  # noqa: F811
    for name, choice in (("ok_btn", "pick"), ("all_btn", "all"), ("cancel_btn", "")):
        box = cd.CloseDialog(None, ROWS, 8)
        getattr(box, name).click()
        assert box.choice == choice
