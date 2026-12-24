"""다른 명령 창의 화면 글을 읽는 작은 도구 — `python console_text.py <프로세스 번호>` (ISSUE-216).

콘솔은 한 프로세스에 하나만 붙을 수 있어 매니저 안에서 붙지 않고, 이 파일을 따로 실행해 읽는다. 읽기만 한다.
"""
from __future__ import annotations

import ctypes
import json
import subprocess
import sys
from ctypes import wintypes


class _Coord(ctypes.Structure):
    _fields_ = [("X", wintypes.SHORT), ("Y", wintypes.SHORT)]


class _Rect(ctypes.Structure):
    _fields_ = [("Left", wintypes.SHORT), ("Top", wintypes.SHORT), ("Right", wintypes.SHORT), ("Bottom", wintypes.SHORT)]


class _Info(ctypes.Structure):
    _fields_ = [("size", _Coord), ("cursor", _Coord), ("attr", wintypes.WORD), ("window", _Rect), ("biggest", _Coord)]


def _read(pid: int) -> dict:
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    k.GetConsoleWindow.restype = wintypes.HWND
    k.GetConsoleScreenBufferInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Info)]
    k.ReadConsoleOutputCharacterW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, _Coord,
                                              ctypes.POINTER(wintypes.DWORD)]
    k.FreeConsole()
    if not k.AttachConsole(pid):
        raise ctypes.WinError(ctypes.get_last_error())
    out = k.CreateFileW("CONOUT$", 0xC0000000, 3, None, 3, 0, None)
    info = _Info()
    if not k.GetConsoleScreenBufferInfo(out, ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    lines = []
    for y in range(info.window.Top, info.window.Bottom + 1):
        buf, got = ctypes.create_unicode_buffer(info.size.X + 1), wintypes.DWORD()
        k.ReadConsoleOutputCharacterW(out, buf, info.size.X, _Coord(0, y), ctypes.byref(got))
        lines.append(buf.value.rstrip())
    return {"hwnd": int(k.GetConsoleWindow() or 0), "text": "\n".join(lines)}


def read(pid: int, timeout: float = 10) -> tuple[int, str]:
    """(창 번호, 지금 보이는 글). 못 읽으면 (0, "")."""
    try:
        done = subprocess.run([sys.executable, __file__, str(pid)], capture_output=True, timeout=timeout,
                              creationflags=subprocess.CREATE_NO_WINDOW)
        got = json.loads(done.stdout.decode("ascii"))
        return int(got["hwnd"]), str(got["text"])
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return 0, ""


if __name__ == "__main__":
    print(json.dumps(_read(int(sys.argv[1]))))   # 아스키로만 내보내 창 글자판(cp949)에 안 걸림
