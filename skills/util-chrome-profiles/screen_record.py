"""화면 기록기 — 선생님이 한 프로필 창에서 손으로 한 번 하는 일을 기록해, 그걸 보고 자동화 단계를 짠다(ISSUE-155).
클릭한 것 + 화면이 바뀔 때마다 주소·단추·입력칸 이름. 입력한 글자는 길이만, 이메일은 <email> 로 가림(비밀번호·내용 안 남김).

python screen_record.py "Profile 32" <출력.jsonl>     # 끝내기: 같은 이름 .stop 파일을 만듦(예: rec.jsonl → rec.stop)
출력은 data_dir 나 임시 폴더에 — 저장소에 넣지 않는다. 요령: docs/knowhow/ui-automation.md §0-1
"""
import ctypes, json, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import new_profile as n
import uiautomation as auto

folder, out = sys.argv[1], Path(sys.argv[2])
stop = out.with_suffix(".stop")
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+")
KEEP = ("ButtonControl", "EditControl", "CheckBoxControl", "RadioButtonControl", "ComboBoxControl",
        "MenuItemControl", "ListItemControl", "TabItemControl", "HyperlinkControl", "WindowControl")
CHROME_UI = {"최소화", "최대화", "복구", "닫기", "뒤로", "앞으로", "새로고침", "홈", "주소창 및 검색창", "새 탭", "탭 검색",
             "확장 프로그램", "작업 확인", "Chrome의 Gemini 열기", "모든 북마크", "앱", "e학습터", "학교"}


def mask(s):
    return EMAIL.sub("<email>", (s or "").strip().replace("\n", " "))[:120]


def write(rec):
    rec["t"] = time.strftime("%H:%M:%S")
    with out.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def screen():
    wins = []
    for w, ctrls, urls in n.snapshot(folder):
        items, seen = [], set()
        for c in ctrls:
            try:
                ct, nm = c.ControlTypeName, mask(c.Name)
            except Exception:
                continue
            if ct not in KEEP or not nm or nm in CHROME_UI:
                continue
            extra = ""
            if ct == "EditControl":
                extra = f" [글자 {len(n._field_value(c))}]"
            key = f"{ct[:-7]}:{nm}{extra}"
            if key not in seen:
                seen.add(key)
                items.append(key)
        wins.append({"title": mask(w.Name), "url": [u[:150] for u in urls if u], "items": items[:150]})
    return wins


def is_mine(hwnd):
    root = ctypes.windll.user32.GetAncestor(hwnd, 2)
    return n._aumid(root) == n.aumid_for(folder)


import threading
lock = threading.Lock()
_write = write
def write(rec):
    with lock:
        _write(rec)
state = {"snap_at": 0.0}


def clicks():
    with auto.UIAutomationInitializerInThread():
        was_down = False
        while not stop.exists():
            down = bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)
            if down and not was_down:
                try:
                    x, y = auto.GetCursorPos()
                    hwnd = ctypes.windll.user32.WindowFromPoint(ctypes.wintypes.POINT(x, y))
                    if is_mine(hwnd):
                        c = auto.ControlFromPoint(x, y)
                        par = c.GetParentControl() if c else None
                        write({"ev": "click", "ctrl": f"{c.ControlTypeName[:-7]}:{mask(c.Name)}" if c else "?",
                               "parent": mask(par.Name) if par else ""})
                        state["snap_at"] = time.time() + 1.2
                except Exception as exc:
                    write({"ev": "click_err", "err": type(exc).__name__})
            was_down = down
            time.sleep(0.03)


import ctypes.wintypes
threading.Thread(target=clicks, daemon=True).start()
write({"ev": "start", "folder": folder})
last_sig, last_full = None, 0.0
while not stop.exists():
    now = time.time()
    if (state["snap_at"] and now >= state["snap_at"]) or now - last_full > 6:
        state["snap_at"] = 0.0
        last_full = now
        try:
            wins = screen()
            sig = json.dumps(wins, ensure_ascii=False)
            if sig != last_sig:
                last_sig = sig
                write({"ev": "screen", "wins": wins})
        except Exception as exc:
            write({"ev": "screen_err", "err": type(exc).__name__})
    time.sleep(0.2)
write({"ev": "stop"})
