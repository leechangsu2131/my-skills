"""작업표시줄에 이 앱만의 단추 — 같은 pythonw 로 도는 다른 앱(스킬 실행기 등)과 한 단추로 묶이지 않게 (util-chrome-profiles ISSUE-127 에서 가져옴).

- QApplication 을 만들기 전에 `use_own_button()` : 이 프로세스의 앱 ID 를 정해 따로 단추가 생김.
- 창을 띄운 뒤 `mark_window(hwnd)` : 그 창에 다시 켜는 명령·이름·아이콘을 붙여 '작업 표시줄에 고정'이 pythonw 가 아니라
  이 앱으로 고정됨 → 고정 순서대로 Win+숫자로 바로 켜기·앞으로.
- `make_icon()` : 글자 하나 둥근 네모 아이콘(.ico 를 데이터 폴더에 저장 — 고정 단추 아이콘용).
"""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

APP_ID = "MySkills.SkillLauncher"
NAME = "스킬 실행기"
LETTER, COLOR = "S", "#188038"


def use_own_button(app_id: str = APP_ID) -> bool:
    try:
        return ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id) == 0
    except Exception:
        return False


def make_icon(path: Path, letter: str = LETTER, color: str = COLOR):
    """QIcon 을 돌려주고 같은 그림을 path(.ico)에 저장. QApplication 뒤에 부른다."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(2, 2, 60, 60), 14, 14)
    p.setPen(QColor("white"))
    font = QFont("Segoe UI", 30)
    font.setBold(True)
    p.setFont(font)
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, letter)
    p.end()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        pm.save(str(path), "ICO")
    except Exception:
        pass
    return QIcon(pm)


def mark_window(hwnd: int, script: str | Path, icon_path: Path, name: str = NAME, app_id: str = APP_ID) -> bool:
    """창 속성에 다시 켜기 명령·이름·아이콘·앱 ID(이 순서 — ID 를 마지막에). 실패해도 앱은 그대로."""
    try:
        from win32com.propsys import propsys, pscon
        exe = Path(sys.executable)
        pyw = exe.with_name("pythonw.exe")
        cmd = f'"{pyw if pyw.exists() else exe}" "{Path(script).resolve()}"'
        store = propsys.SHGetPropertyStoreForWindow(int(hwnd), propsys.IID_IPropertyStore)
        for key, value in ((pscon.PKEY_AppUserModel_RelaunchCommand, cmd),
                           (pscon.PKEY_AppUserModel_RelaunchDisplayNameResource, name),
                           (pscon.PKEY_AppUserModel_RelaunchIconResource, f"{icon_path},0"),
                           (pscon.PKEY_AppUserModel_ID, app_id)):
            store.SetValue(key, propsys.PROPVARIANTType(value))
        store.Commit()
        return True
    except Exception:
        return False
