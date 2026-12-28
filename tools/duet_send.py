"""듀엣(claude.ai/duet) 창에 지시서를 보낸다. 클립보드·키 입력을 쓰지 않고, 앞으로 나온 창은 바로 쓰던 창으로 되돌린다.

  python tools/duet_send.py <지시서.md>             보내기
  python tools/duet_send.py <지시서.md> --trial 5   칸에 넣었다가 지우기만 다섯 번(보내지 않음)
듀엣 창이 열려 있어야 한다(다른 탭 뒤에 가려져 있으면 잠깐 바꿨다가 되돌린다). 쓰던 글이 있거나 넣은 글이 다르면 보내지 않는다.
글을 넣거나 단추를 누르면 크롬이 스스로 앞으로 나온다 → 크롬 매니저 keep_foreground 와 같은 방법으로 되돌린다.
"""
import argparse, ctypes, sys, time
import uiautomation as auto
import win32api, win32con, win32gui, win32process

user32 = ctypes.windll.user32


def activate(hwnd):
    me, fg = win32api.GetCurrentThreadId(), win32gui.GetForegroundWindow()
    th = win32process.GetWindowThreadProcessId(fg)[0] if fg else 0
    on = bool(th and th != me and user32.AttachThreadInput(me, th, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if on:
            user32.AttachThreadInput(me, th, False)


def idle():
    """마지막 자판·마우스 입력 뒤 지난 초."""
    class Info(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("tick", ctypes.c_uint)]
    info = Info(ctypes.sizeof(Info), 0)
    user32.GetLastInputInfo(ctypes.byref(info))
    return ((ctypes.windll.kernel32.GetTickCount() - info.tick) & 0xFFFFFFFF) / 1000


def quietly(duet, home, act, settle=0.8, must=False):
    """손이 1.5초 쉴 때 act() 를 하고, 듀엣이 앞에 나오면 쓰던 창으로 되돌린다. (앞에 있던 초, 돌아왔나)

    치는 중에 하면 그 0.05초 사이 글자가 듀엣 칸으로 샌다(12-26 'ㅓㄴ'). 60초 안에 안 쉬면 멈춘다(must 면 그냥 한다)."""
    end = time.monotonic() + 60
    while idle() < 1.5 and time.monotonic() < end:
        time.sleep(0.1)
    if idle() < 1.5 and not must:
        sys.exit("계속 치고 계셔서 멈춤 - 칸에 글이 남아 있을 수 있음")
    now_front = win32gui.GetForegroundWindow()
    if now_front and now_front != duet:
        home = now_front
    elif now_front == duet and not must:
        sys.exit("듀엣이 든 창을 쓰고 계셔서 멈춤 - 칸에 글이 남아 있을 수 있음")
    act()
    start = time.monotonic(); calm = start; front = 0.0; last = start; tried = 0.0
    while time.monotonic() - start < 6:
        time.sleep(0.05)
        now = time.monotonic()
        if win32gui.GetForegroundWindow() == duet:
            front += now - last; calm = now
            if now - tried > 0.25:
                activate(home); tried = now
        elif now - calm >= settle:
            return front, True
        last = now
    return front, win32gui.GetForegroundWindow() != duet


def hidden_tab():
    """듀엣이 다른 탭 뒤에 있으면 (창, 듀엣 탭, 지금 보이는 탭). 없으면 None. 창 40개에 몇 초."""
    wins = []
    win32gui.EnumWindows(lambda h, _: wins.append(h) if win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h).endswith(" - Chrome") else None, None)
    for h in wins:
        tabs = [c for c, _ in auto.WalkControl(auto.ControlFromHandle(h), maxDepth=9) if c.ControlTypeName == "TabItemControl"]
        duet = [t for t in tabs if "Claude Duet - Claude" in t.Name]
        if duet:
            return h, duet[0], next((t for t in tabs if t.GetSelectionItemPattern().IsSelected), None)
    return None


def main():
    """듀엣 탭이 가려져 있으면 잠깐 그 탭으로 바꿔 보내고, 보시던 탭으로 되돌린다."""
    home, found = win32gui.GetForegroundWindow(), None
    if not any_duet():
        found = hidden_tab()
        if found and found[0] == home:
            return print("듀엣이 든 창을 쓰고 계셔서 멈춤") or 1
        if found:
            quietly(found[0], home, lambda: found[1].GetSelectionItemPattern().Select())
            time.sleep(1.5)
    try:
        return send()
    finally:
        if found and found[2]:
            quietly(found[0], home, lambda: found[2].GetSelectionItemPattern().Select(), must=True)


def any_duet():
    hit = []
    win32gui.EnumWindows(lambda h, _: hit.append(h) if win32gui.IsWindowVisible(h) and "Claude Duet - Claude" in win32gui.GetWindowText(h) else None, None)
    return hit


def send():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(); ap.add_argument("file"); ap.add_argument("--trial", type=int, default=0)
    ap.add_argument("--clear", default="", help="선생님이 지워도 된다고 한 글. 칸에 남은 글이 이것과 똑같을 때만 덮어쓴다")
    a = ap.parse_args()
    msg = open(a.file, encoding="utf-8-sig").read().strip()
    wins = any_duet()
    if not msg or not wins:
        return print("지시서가 비었거나 듀엣 창이 없음(claude.ai/duet 을 먼저 연다)") or 1
    duet, home = wins[0], win32gui.GetForegroundWindow()
    if not home or home == duet:
        return print("듀엣 창을 쓰고 계시거나 앞 창을 알 수 없어 멈춤") or 1
    root = auto.ControlFromHandle(duet)
    box = root.EditControl(searchDepth=60, RegexName=".*메시지 보내기.*")
    if not box.Exists(4, 0.5):
        return print("입력칸을 못 찾음") or 1
    read = lambda: (box.GetValuePattern().Value or "").replace("\r\n", "\n").strip()
    put = lambda text: box.GetValuePattern().SetValue(text)
    if read() and read() != a.clear.strip():
        return print(f"쓰던 글이 있어 멈춤: {read()[:80]!r}") or 1
    if a.trial:
        bad = 0
        for i in range(a.trial):
            home = win32gui.GetForegroundWindow()
            t1, ok1 = quietly(duet, home, lambda: put(msg)); same = read() == msg
            t2, ok2 = quietly(duet, home, lambda: put("")); empty = not read()
            good = ok1 and ok2 and same and empty; bad += not good
            print(f"[{i + 1}] 넣음={same} 지움={empty} 돌아옴={ok1 and ok2} 앞에 있던 시간 {t1:.2f}+{t2:.2f}초")
            if not good:
                break
        return 1 if bad else 0
    t1, ok = quietly(duet, home, lambda: put(msg))
    if read() != msg:
        return print("넣은 글이 달라 안 보냄 - 칸에 글이 남아 있을 수 있음") or 1
    button = root.ButtonControl(searchDepth=60, RegexName="^(보내기|메시지 보내기|Send|Send message)$")
    if not button.Exists(3, 0.3) or not button.IsEnabled:
        return print("보내기 단추를 못 찾아 안 보냄 - 칸에 글이 남아 있음") or 1
    t2, ok2 = quietly(duet, home, lambda: button.GetInvokePattern().Invoke())
    left = read()
    print("눌렀지만 칸에 글이 남음 - 화면 확인 필요" if left else f"보냄 ({len(msg)}자)", f"/ 앞에 있던 시간 {t1 + t2:.2f}초, 쓰던 창으로 돌아옴={ok and ok2}")
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
