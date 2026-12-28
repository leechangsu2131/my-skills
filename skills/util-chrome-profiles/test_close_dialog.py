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


def test_never_only_remembers_and_enables_button(qapp):  # noqa: F811
    program = {"key": "editor.exe", "name": "편집기", "mb": 200, "hours": 4, "why": "오래 씀"}
    box = cd.CloseDialog(None, [], 0, programs=[program])
    choice = box.program_prefs["editor.exe"]
    assert not box.ok_btn.isEnabled()
    choice.setCurrentIndex(2)
    assert box.ok_btn.isEnabled() and box.ok_btn.text() == "기억하기"
    assert box.picked() == [] and box.picked_programs() == []
    box.ok_btn.click()
    assert box.choice == "pick" and box.program_preferences() == {"editor.exe": "never"}


def test_program_only_dialog_hides_repeated_window_copy(qapp):  # noqa: F811
    program = {"key": "editor.exe", "name": "편집기", "mb": 200, "hours": 4, "why": "오래 씀"}
    box = cd.CloseDialog(None, [], 0, programs=[program])
    box.show()
    qapp.processEvents()
    assert not box.sub.isVisible()
    assert not box.ask_btn.isVisible()
    assert not any(getattr(box.layout().itemAt(i).widget(), "text", lambda: "")() == "안 쓰시는 프로그램"
                   for i in range(box.layout().count()) if box.layout().itemAt(i).widget())
    box.close()


def test_tall_dialogs_stay_within_screen_and_keep_buttons_inside(qapp):  # noqa: F811
    program = lambda n: [{"key": f"app{i}.exe", "name": f"프로그램 {i}", "mb": 200,
                          "hours": 4, "why": "오래 씀"} for i in range(n)]
    for window_count, program_count in ((3, 0), (10, 2), (25, 3), (40, 8)):
        rows = [(i, f"창 {i}", True, "끝남") for i in range(window_count)]
        box = cd.CloseDialog(None, rows, window_count, programs=program(program_count))
        box.show()
        qapp.processEvents()
        assert box.height() <= 640
        button_bottom = box.ok_btn.mapTo(box, box.ok_btn.rect().bottomRight()).y()
        assert button_bottom < box.height()
        box.close()


def test_program_heading_only_when_windows_and_programs_exist(qapp):  # noqa: F811
    program = {"key": "editor.exe", "name": "편집기", "mb": 200, "hours": 4, "why": "오래 씀"}
    windows = [(1, "창 1", True, "끝남")]
    both = cd.CloseDialog(None, windows, 1, programs=[program])
    only_windows = cd.CloseDialog(None, windows, 1)
    only_program = cd.CloseDialog(None, [], 0, programs=[program])
    assert hasattr(both, "program_heading")
    assert not hasattr(only_windows, "program_heading")
    assert not hasattr(only_program, "program_heading")
    assert only_program.height() < 200
