"""⌨ 양쪽 Shift 단축키를 **진짜 키 신호**(SendInput)로 눌러 본다. 안 보이는 크롬의 가짜 키로는 못 잡는 것만 본다(ISSUE-063).

    C:\\Python313\\python.exe checks/shift_real_keys.py

손이 12초 쉬면 작은 시험 창을 2초쯤 앞에 띄웠다 닫고, 쓰던 창을 다시 앞으로 둔다. 시험 창이 맨 앞이 아니면 키를 보내지 않는다.
`web/` 만 보여 주는 임시 서버라 자료·Supabase 는 안 쓴다.
"""
import ctypes
import ctypes.wintypes as w
import functools
import http.server
import sys
import tempfile
import threading
import time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.stdout.reconfigure(encoding="utf-8")
WEB = Path(__file__).resolve().parents[1] / "web"
TITLE = "REALKEYTEST"
LEFT, RIGHT = 0x2A, 0x36   # 스캔 코드
u, k = ctypes.windll.user32, ctypes.windll.kernel32


class LastInput(ctypes.Structure): _fields_ = [("cb", w.UINT), ("t", w.DWORD)]
class KeyInput(ctypes.Structure): _fields_ = [("vk", w.WORD), ("sc", w.WORD), ("fl", w.DWORD), ("t", w.DWORD), ("x", ctypes.c_void_p)]
class Union(ctypes.Union): _fields_ = [("ki", KeyInput), ("pad", ctypes.c_byte * 32)]
class Input(ctypes.Structure): _fields_ = [("type", w.DWORD), ("u", Union)]


def idle() -> float:
    li = LastInput(ctypes.sizeof(LastInput)); u.GetLastInputInfo(ctypes.byref(li))
    return ((k.GetTickCount() - li.t) & 0xFFFFFFFF) / 1000


def key(sc: int, up: bool = False) -> None:
    i = Input(1, Union(ki=KeyInput(0, sc, 8 | (2 if up else 0), 0, None)))
    u.SendInput(1, ctypes.byref(i), ctypes.sizeof(Input)); time.sleep(.09)


def to_front(h: int) -> None:
    other = u.GetWindowThreadProcessId(u.GetForegroundWindow(), None); me = k.GetCurrentThreadId()
    u.AttachThreadInput(me, other, True)
    u.ShowWindow(h, 6); u.ShowWindow(h, 9); u.SetForegroundWindow(h)   # 줄였다 되살려야 앞으로 나온다
    u.AttachThreadInput(me, other, False); time.sleep(.4)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


t0 = time.time()
while idle() < 12:
    if time.time() - t0 > 40: sys.exit("손이 안 쉬어 시험 못 함 — 나중에 다시")
    time.sleep(.5)
before = u.GetForegroundWindow()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(WEB)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
res = []
try:
    with tempfile.TemporaryDirectory(prefix="shiftkey-", ignore_cleanup_errors=True) as prof, sync_playwright() as p:
        b = p.chromium.launch_persistent_context(prof, channel="chrome", headless=False, no_viewport=True, args=[
            f"--app=http://127.0.0.1:{srv.server_port}/", "--window-size=500,400", "--window-position=40,40"])
        pg = b.pages[0]; pg.wait_for_timeout(1500)
        pg.evaluate("t=>{window.L=[];window.addEventListener('keydown',e=>L.push(e.code+(e.repeat?' 반복':'')),true);document.title=t}", TITLE)
        pg.wait_for_timeout(400)
        h = u.FindWindowW(None, TITLE); to_front(h)
        is_open = lambda: pg.evaluate("!!document.querySelector('#keyMenu[open]')")
        for name, keys, want in (("왼쪽 → 오른쪽 함께", (LEFT, RIGHT), True), ("왼쪽 하나만", (LEFT,), False),
                                 ("오른쪽 → 왼쪽 함께", (RIGHT, LEFT), True), ("오른쪽 하나만", (RIGHT,), False)):
            if u.GetForegroundWindow() != h: res.append(False); print("✘ 시험 창이 맨 앞이 아니라 키를 안 보냄"); break
            pg.evaluate("L.length=0")
            for sc in keys: key(sc)
            time.sleep(.1); got = is_open()
            for sc in (*reversed(keys), LEFT, RIGHT): key(sc, True)
            res.append(got == want); print("✔" if got == want else "✘", name, "열림" if got else "안 열림", pg.evaluate("L"))
            pg.evaluate("document.querySelector('#keyMenu')?.close()")
        b.close()
finally:
    srv.shutdown(); u.SetForegroundWindow(before)
print(f"{sum(res)}/4"); sys.exit(0 if res == [True] * 4 else 1)
