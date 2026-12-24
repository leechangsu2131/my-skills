"""작업표시줄에 이 앱만의 단추 — 같은 pythonw 로 도는 다른 앱(스킬 실행기 등)과 한 단추로 묶이지 않게 (ISSUE-127).

- QApplication 을 만들기 전에 `use_own_button()` : 이 프로세스의 앱 ID 를 정해 따로 단추가 생김.
- 창을 띄운 뒤 `mark_window(hwnd)` : 그 창에 다시 켜는 명령·이름·아이콘을 붙여 '작업 표시줄에 고정'이 pythonw 가 아니라
  이 앱으로 고정됨 → 고정 순서대로 Win+숫자로 바로 켜기·앞으로.
- `make_icon()` : 글자 하나 둥근 네모 아이콘(.ico 를 데이터 폴더에 저장 — 고정 단추 아이콘용).
"""
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

APP_ID = "MySkills.ChromeProfiles"
NAME = "크롬 프로필"
LETTER, COLOR = "C", "#1a73e8"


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
    save_icon_file(path, pm)
    return QIcon(pm)


def save_icon_file(path: Path, pm) -> bool:
    """그림이 같으면 안 쓰고, 다르면 임시 파일에 다 쓴 뒤 한 번에 바꿔 넣는다.
    창이 묶일 때마다 같은 .ico 를 다시 쓰면 탐색기가 쓰는 도중의 파일을 읽어 흰 문서 아이콘이 됨(ISSUE-148)."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    try:
        data = QByteArray()
        buf = QBuffer(data)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        pm.save(buf, "ICO")
        buf.close()
        raw = bytes(data)
        if not raw:
            return False
        if path.is_file() and path.read_bytes() == raw:
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(raw)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


def _put(store, values, propsys) -> bool:
    """속성을 적는다. 모두 이미 그대로면 안 쓴다 — 쓸 때마다 탐색기가 그림을 새로 읽는다(ISSUE-236). 썼으면 True."""
    try:
        if all(str(store.GetValue(key).GetValue()) == str(value) for key, value in values):
            return False
    except Exception:   # 못 읽으면 예전처럼 그냥 쓴다
        pass
    for key, value in values:
        store.SetValue(key, propsys.PROPVARIANTType(value))
    store.Commit()
    return True


def reload_button(*hwnds: int) -> bool:
    """단추 그림이 비었을 때 탐색기가 새로 읽게 한다 — 앱 ID 를 잠깐 바꿨다 되돌린다. 그림 주소를 다시 쓰거나
    SHChangeNotify 로 알리는 것은 안 먹혔다(12-25, ISSUE-236). 같은 단추의 창은 한꺼번에 넘긴다."""
    try:
        import time
        from win32com.propsys import propsys, pscon
        key, found = pscon.PKEY_AppUserModel_ID, []
        for hwnd in hwnds:
            store = propsys.SHGetPropertyStoreForWindow(int(hwnd), propsys.IID_IPropertyStore)
            app_id = store.GetValue(key).GetValue()
            if app_id and str(app_id).startswith("MySkills."):
                found.append((store, str(app_id)))
        for suffix in (".R", ""):
            for store, app_id in found:
                store.SetValue(key, propsys.PROPVARIANTType(app_id + suffix))
                store.Commit()
            if suffix:
                time.sleep(0.05)
        return bool(found)
    except Exception:
        return False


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


RELAUNCH_PROPS = (("MySkills.OrigRelaunchCommand", "PKEY_AppUserModel_RelaunchCommand"),
                  ("MySkills.OrigRelaunchName", "PKEY_AppUserModel_RelaunchDisplayNameResource"),
                  ("MySkills.OrigRelaunchIcon", "PKEY_AppUserModel_RelaunchIconResource"))


def remember_app_id(hwnd: int) -> str | None:
    """그룹 앱 ID 를 붙이기 전에 Chrome 원래 ID 를 창 속성에 보관한다."""
    import ctypes
    from win32com.propsys import propsys, pscon
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    user32.GetPropW.restype = ctypes.c_void_p
    user32.SetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p]
    user32.SetPropW.restype = ctypes.c_bool
    user32.RemovePropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    kernel32.GlobalAddAtomW.argtypes = [ctypes.c_wchar_p]
    kernel32.GlobalAddAtomW.restype = ctypes.c_ushort
    kernel32.GlobalGetAtomNameW.argtypes = [ctypes.c_ushort, ctypes.c_wchar_p, ctypes.c_int]
    kernel32.GlobalGetAtomNameW.restype = ctypes.c_uint
    kernel32.GlobalDeleteAtom.argtypes = [ctypes.c_ushort]
    atom = user32.GetPropW(int(hwnd), "MySkills.OrigAppId")
    if atom:
        buf = ctypes.create_unicode_buffer(512)
        return buf.value if kernel32.GlobalGetAtomNameW(atom, buf, len(buf)) else None
    store = propsys.SHGetPropertyStoreForWindow(int(hwnd), propsys.IID_IPropertyStore)
    original = store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue()
    if not original:
        return None
    atom = kernel32.GlobalAddAtomW(str(original))
    if not atom:
        return None
    if not user32.SetPropW(int(hwnd), "MySkills.OrigAppId", atom):
        kernel32.GlobalDeleteAtom(atom)
        return None
    # Chrome 이 붙여 둔 다시 켜기 속성(고정 단추용)도 보관 — 끌 때 그대로 되돌림
    for prop, key in RELAUNCH_PROPS:
        try:
            value = store.GetValue(getattr(pscon, key)).GetValue()
        except Exception:
            value = None
        if value and len(str(value)) < 250:
            a = kernel32.GlobalAddAtomW(str(value))
            if a and not user32.SetPropW(int(hwnd), prop, a):
                kernel32.GlobalDeleteAtom(a)
    return str(original)


def restore_window(hwnd: int) -> bool:
    """보관한 원래 앱 ID 를 마지막에 복원하고 창 속성·atom 을 정리한다."""
    import ctypes
    from win32com.propsys import propsys, pscon
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    user32.GetPropW.restype = ctypes.c_void_p
    user32.RemovePropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    kernel32.GlobalGetAtomNameW.argtypes = [ctypes.c_ushort, ctypes.c_wchar_p, ctypes.c_int]
    kernel32.GlobalGetAtomNameW.restype = ctypes.c_uint
    kernel32.GlobalDeleteAtom.argtypes = [ctypes.c_ushort]
    atom = user32.GetPropW(int(hwnd), "MySkills.OrigAppId")
    if not atom:
        return False
    buf = ctypes.create_unicode_buffer(512)
    if not kernel32.GlobalGetAtomNameW(atom, buf, len(buf)):
        return False
    try:
        store = propsys.SHGetPropertyStoreForWindow(int(hwnd), propsys.IID_IPropertyStore)
        import pythoncom
        for prop, key in RELAUNCH_PROPS:   # 다시 켜기 속성: 보관한 원래 값, 없었으면 비움
            a = user32.GetPropW(int(hwnd), prop)
            old = ctypes.create_unicode_buffer(512)
            if a and kernel32.GlobalGetAtomNameW(a, old, len(old)):
                store.SetValue(getattr(pscon, key), propsys.PROPVARIANTType(old.value))
            else:
                store.SetValue(getattr(pscon, key), propsys.PROPVARIANTType(None, pythoncom.VT_EMPTY))
            if a:
                user32.RemovePropW(int(hwnd), prop)
                kernel32.GlobalDeleteAtom(a)
        store.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType(buf.value))   # ID 는 마지막
        store.Commit()
        user32.RemovePropW(int(hwnd), "MySkills.OrigAppId")
        kernel32.GlobalDeleteAtom(atom)
        return True
    except Exception:
        return False


OTHER_APP_ID = "MySkills.Other"
OTHER_NAME = "기타 브라우저 창"
OTHER_LETTER, OTHER_COLOR = "기", "#808080"


def mark_group(hwnd: int, name: str, number: int, command: str, icon_path: Path,
               app_id: str | None = None) -> bool:
    """원래 ID 를 남긴 뒤 표시 이름·아이콘·재실행 명령·그룹 ID 순으로 지정한다."""
    try:
        if not remember_app_id(hwnd):
            return False
        from win32com.propsys import propsys, pscon
        store = propsys.SHGetPropertyStoreForWindow(int(hwnd), propsys.IID_IPropertyStore)
        target_id = app_id or f"MySkills.Group.{number}"
        values = ((pscon.PKEY_AppUserModel_RelaunchDisplayNameResource, name),
                  (pscon.PKEY_AppUserModel_RelaunchIconResource, f"{icon_path},0"),
                  (pscon.PKEY_AppUserModel_RelaunchCommand, command),
                  (pscon.PKEY_AppUserModel_ID, target_id))
        _put(store, values, propsys)
        return True
    except Exception:
        return False


def window_exe(hwnd: int) -> str:
    """창을 가진 프로세스의 실행 파일 경로(못 읽으면 '')."""
    try:
        import win32api, win32con, win32process
        pid = win32process.GetWindowThreadProcessId(int(hwnd))[1]
        handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        try:
            return win32process.GetModuleFileNameEx(handle, 0)
        finally:
            win32api.CloseHandle(handle)
    except Exception:
        return ""


def mark_other(hwnd: int, icon_path: Path, name: str = OTHER_NAME,
               app_id: str = OTHER_APP_ID) -> bool:
    """기타 브라우저 창을 한 단추로 묶는다(다시 켜기 명령은 빈값, ID 를 마지막에)."""
    try:
        if not remember_app_id(hwnd):
            return False
        from win32com.propsys import propsys, pscon
        store = propsys.SHGetPropertyStoreForWindow(int(hwnd), propsys.IID_IPropertyStore)
        # 다시 켜기 명령을 빈 글로 넣으면 예외가 나 ID 까지 못 감 · 명령이 없으면 윈도우가 아이콘도 안 씀
        # → 그 창 프로세스 실행 파일을 명령으로(12-19 9222 창이 '기' 단추로 안 묶인 까닭, ISSUE-148)
        values = ((pscon.PKEY_AppUserModel_RelaunchDisplayNameResource, name),
                  (pscon.PKEY_AppUserModel_RelaunchIconResource, f"{icon_path},0"),
                  (pscon.PKEY_AppUserModel_RelaunchCommand, f'"{window_exe(hwnd) or "chrome.exe"}"'),
                  (pscon.PKEY_AppUserModel_ID, app_id))
        _put(store, values, propsys)
        return True
    except Exception:
        return False
