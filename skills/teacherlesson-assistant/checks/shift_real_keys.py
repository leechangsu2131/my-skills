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
PROBE, LEFT, RIGHT = 0x1E, 0x2A, 0x36   # 스캔 코드 (A, 왼쪽 Shift, 오른쪽 Shift)
CASES = (
    ("왼쪽 → 오른쪽 함께", (LEFT, RIGHT), False, True),
    ("왼쪽 하나만", (LEFT,), False, False),
    ("오른쪽 → 왼쪽 함께", (RIGHT, LEFT), False, True),
    ("오른쪽 하나만", (RIGHT,), False, False),
    ("왼쪽 → 뗌 → 오른쪽", (LEFT, RIGHT), True, True),
    ("오른쪽 → 뗌 → 왼쪽", (RIGHT, LEFT), True, True),
)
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


def fg_desc() -> str:
    fh = u.GetForegroundWindow()
    if not fh:
        return "(없음)"
    cls_buf = ctypes.create_unicode_buffer(128)
    title_buf = ctypes.create_unicode_buffer(128)
    u.GetClassNameW(fh, cls_buf, 128)
    u.GetWindowTextW(fh, title_buf, 128)
    return f"{cls_buf.value}:{title_buf.value!r}"


def fmt_events(events: list[dict]) -> str:
    parts = []
    for ev in events:
        if ev.get("t") == "blur":
            parts.append("blur")
        else:
            rep = "반복" if ev.get("repeat") else "처음"
            parts.append(f"{ev.get('t')}:{ev.get('code')!r}(loc={ev.get('loc')},{rep})")
    return "[" + ", ".join(parts) + "]"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


t0 = time.time()
while idle() < 12:
    if time.time() - t0 > 40:
        print("시험 못 함 — 손이 안 쉬어 나중에 다시")
        sys.exit(2)
    time.sleep(.5)
before = u.GetForegroundWindow()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(WEB)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
res = []
untested = False
try:
    with tempfile.TemporaryDirectory(prefix="shiftkey-", ignore_cleanup_errors=True) as prof, sync_playwright() as p:
        b = p.chromium.launch_persistent_context(prof, channel="chrome", headless=False, no_viewport=True, args=[
            f"--app=http://127.0.0.1:{srv.server_port}/", "--window-size=500,400", "--window-position=40,40"])
        pg = b.pages[0]; pg.wait_for_timeout(1500)
        pg.evaluate("""t=>{
            window.L=[];
            const rec=(k,e)=>window.L.push(k==='blur'?{t:k}:{t:k,code:e.code,loc:e.location,repeat:!!e.repeat});
            window.addEventListener('keydown',e=>rec('down',e),true);
            window.addEventListener('keyup',e=>rec('up',e),true);
            window.addEventListener('blur',()=>rec('blur'));
            document.title=t;
        }""", TITLE)
        pg.wait_for_timeout(400)
        h = u.FindWindowW(None, TITLE); to_front(h)
        if u.GetForegroundWindow() != h:
            print(f"시험 못 함 — 시험 창이 맨 앞이 아님 (앞 창: {fg_desc()})")
            untested = True
        else:
            # 먼저 글자 키(A) 하나로 진짜 키 신호가 페이지에 들어오는지 확인한다
            pg.evaluate("document.activeElement?.blur(); L.length=0")
            key(PROBE); key(PROBE, True); time.sleep(.1)
            probe_evs = pg.evaluate("L")
            if not any(ev.get("t") == "down" and ev.get("code") == "KeyA" for ev in probe_evs):
                print(f"시험 못 함 — 글자 키(A) 신호가 안 들어옴 (받은 신호: {fmt_events(probe_evs)}, 앞 창: {fg_desc()})")
                untested = True
            else:
                print("신호 확인(A):", fmt_events(probe_evs))
                is_open = lambda: pg.evaluate("!!document.querySelector('#keyMenu[open]')")
                for name, keys, seq, want in CASES:
                    if u.GetForegroundWindow() != h:
                        print(f"시험 못 함 — {name} 전에 시험 창이 맨 앞이 아님 (앞 창: {fg_desc()})")
                        untested = True
                        break
                    pg.evaluate("L.length=0")
                    if seq:
                        for sc in keys:
                            key(sc); key(sc, True)
                    else:
                        for sc in keys:
                            key(sc)
                    time.sleep(.1); got = is_open()
                    for sc in (*reversed(keys), LEFT, RIGHT): key(sc, True)
                    evs = pg.evaluate("L")
                    if not evs:
                        print(f"시험 못 함 — {name} 신호가 0개 (앞 창: {fg_desc()})")
                        untested = True
                        break
                    res.append(got == want)
                    print("✔" if got == want else "✘", name, "열림" if got else "안 열림", fmt_events(evs))
                    pg.evaluate("document.querySelector('#keyMenu')?.close()")
        b.close()
finally:
    srv.shutdown()
    if before:
        u.SetForegroundWindow(before)
if untested:
    print(f"시험 못 함 ({len(res)}/{len(CASES)} 측정됨)")
    sys.exit(2)
print(f"{sum(res)}/{len(CASES)}")
sys.exit(0 if len(res) == len(CASES) and all(res) else 1)
