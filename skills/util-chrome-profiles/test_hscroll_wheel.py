"""아래쪽 설정 줄(_HScrollArea) 마우스 휠 가로 스크롤 시험(ISSUE-174)."""
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QHBoxLayout, QLabel, QSpinBox, QVBoxLayout, QWidget

import chrome_profiles as cp


def _wheel_event(dx: int = 0, dy: int = 0, modifiers=Qt.KeyboardModifier.NoModifier) -> QWheelEvent:
    return QWheelEvent(
        QPointF(10, 10),
        QPointF(10, 10),
        QPoint(0, 0),
        QPoint(dx, dy),
        Qt.MouseButton.NoButton,
        modifiers,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )


def _flush():
    app = QApplication.instance()
    if app is not None:
        app.processEvents()


def test_hscroll_vertical_horizontal_and_shift_wheel_scrolls(qapp):
    inner = QWidget()
    lay = QHBoxLayout(inner)
    for i in range(10):
        lbl = QLabel(f"긴 설정 항목 {i}")
        lbl.setFixedWidth(140)
        lay.addWidget(lbl)

    area = cp._HScrollArea(inner)
    area.resize(300, 80)
    area.show()
    _flush()

    sb = area.horizontalScrollBar()
    assert sb.maximum() > 0
    assert sb.value() == 0

    # 세로 휠 아래로 → 오른쪽으로 이동
    QApplication.sendEvent(area.viewport(), _wheel_event(dy=-120))
    after_down = sb.value()
    assert after_down > 0

    # 세로 휠 위로 → 왼쪽으로 이동
    QApplication.sendEvent(area.viewport(), _wheel_event(dy=120))
    assert sb.value() < after_down

    # 가로 휠(angleDelta().x()) → 오른쪽 이동
    prev = sb.value()
    QApplication.sendEvent(area.viewport(), _wheel_event(dx=-120))
    assert sb.value() > prev

    # Shift + 세로 휠 → 왼쪽/오른쪽 이동
    prev = sb.value()
    QApplication.sendEvent(area.viewport(), _wheel_event(dy=-120, modifiers=Qt.KeyboardModifier.ShiftModifier))
    assert sb.value() > prev
    area.close()


def test_hscroll_combo_and_spin_wheel_scrolls_row_without_changing_value(qapp):
    inner = QWidget()
    lay = QHBoxLayout(inner)
    combo_before = QComboBox()
    combo_before.addItems(["모드1", "모드2", "모드3"])
    combo_before.setFixedWidth(250)
    spin_after = QSpinBox()
    spin_after.setRange(0, 100)
    spin_after.setValue(42)
    spin_after.setFixedWidth(250)
    filler = QLabel("오른쪽 여백")
    filler.setFixedWidth(400)
    lay.addWidget(combo_before)
    lay.addWidget(spin_after)
    lay.addWidget(filler)

    # _HScrollArea 생성 전에 guard_wheel 설치
    cp.guard_wheel(combo_before)
    area = cp._HScrollArea(inner)
    # _HScrollArea 생성 후에 guard_wheel 설치(두 순서 모두 동작해야 함)
    cp.guard_wheel(spin_after)
    area.resize(260, 80)
    area.show()
    _flush()

    sb = area.horizontalScrollBar()
    assert sb.maximum() > 0
    combo_before.clearFocus()
    spin_after.clearFocus()

    QApplication.sendEvent(combo_before, _wheel_event(dy=-120))
    assert combo_before.currentIndex() == 0
    v1 = sb.value()
    assert v1 > 0

    QApplication.sendEvent(spin_after, _wheel_event(dy=-120))
    assert spin_after.value() == 42
    assert sb.value() > v1
    area.close()


def test_hscroll_passes_wheel_to_parent_when_wide_enough(qapp):
    received = []

    class ParentSpy(QWidget):
        def wheelEvent(self, event):
            received.append(event.angleDelta().y())
            event.accept()

    parent = ParentSpy()
    vbox = QVBoxLayout(parent)
    inner = QWidget()
    lay = QHBoxLayout(inner)
    lbl = QLabel("짧은 설정")
    lbl.setFixedWidth(80)
    combo = QComboBox()
    combo.addItems(["옵션1", "옵션2", "옵션3"])
    cp.guard_wheel(combo)
    lay.addWidget(lbl)
    lay.addWidget(combo)
    area = cp._HScrollArea(inner)
    vbox.addWidget(area)
    parent.resize(600, 200)
    parent.show()
    _flush()

    assert area.horizontalScrollBar().maximum() == 0
    combo.clearFocus()
    # 실제 마우스 휠 전달 경로(windowHandle)로 보내 부모 전파를 확인한다.
    lbl_pos = lbl.mapTo(parent, lbl.rect().center())
    QTest.wheelEvent(parent.windowHandle(), lbl_pos, QPoint(0, -120))
    _flush()
    assert received == [-120]

    received.clear()
    combo_pos = combo.mapTo(parent, combo.rect().center())
    QTest.wheelEvent(parent.windowHandle(), combo_pos, QPoint(0, -120))
    _flush()
    assert combo.currentIndex() == 0
    assert received == [-120]
    parent.close()
