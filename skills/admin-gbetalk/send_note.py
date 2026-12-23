# -*- coding: utf-8 -*-
"""지비톡 쪽지 보내기 — 채우고 멈춤(fill) → 화면을 확인한 뒤 보내기(send).

  python send_note.py fill --to 홍길동 --school 화천초등학교 --body-file 글.txt [--attach 파일 ...]
  python send_note.py send --confirm SEND_NOTE     (fill 로 채운 그 창에서만 [전송])
  python send_note.py cancel                       (채운 창을 보내지 않고 닫기)

- 받는 사람이 여럿이면 --to 를 여러 번. 이름이 같은 사람은 --school 로 고른다(기본값: 환경변수 ADMIN_GBETALK__SCHOOL).
  이름·학교가 둘 다 맞는 줄이 하나가 아니면 고르지 않고 멈춘다.
- 마우스·키보드·클립보드를 쓰지 않는다(창에 메시지만 보냄) → 선생님이 다른 일을 하는 중에도 된다. 지비톡 메인 창은 켜져 있어야 한다.
- 대화방(여러 명이 이야기하는 창)은 chat_room.py.
- fill 은 [전송]을 누르지 않는다. 채운 화면은 data_dir()/send_note/before_send.png — 받는 사람·글·첨부를 눈으로 확인하고 send.
- send 는 그 사이 글·받는 사람이 바뀌었으면 멈추고, 보낸 뒤 '보낸쪽지' 탭을 after_send.png 로 남긴다.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import time
from datetime import datetime

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents
                            if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir, load_env  # noqa: E402

SKILL_DIR = pathlib.Path(__file__).resolve().parent
OCR_PS1 = SKILL_DIR / "scripts" / "ocr_lines.ps1"
CONFIRM = "SEND_NOTE"
ROW_H = 50                       # '사용자 추가' 검색 결과 한 줄 높이(이름 줄 + 학교 줄)
WM_SETTEXT, WM_CHAR, BM_CLICK = 0x000C, 0x0102, 0x00F5


# ──────────────────────────── 판단 (윈도우 없이 시험 가능) ────────────────────────────

def norm(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def close_to(text: str, word: str) -> float:
    """text 안에서 word 와 가장 비슷한 토막의 닮은 정도(0~1). 글자 인식이 한두 글자 틀려도 견디게."""
    t, w = norm(text), norm(word)
    if w in t:
        return 1.0
    n = len(w)
    return max((sum(a == b for a, b in zip(t[i:i + n], w)) / n for i in range(max(1, len(t) - n + 1))), default=0.0)


def pick_row(lines: list[tuple[int, str]], name: str, school: str, row_h: int = ROW_H) -> tuple[int, bool]:
    """OCR 줄 [(y, 글)] 에서 이름과 학교가 둘 다 맞는 결과 줄 → (줄 번호, 학교 이름을 똑똑히 읽었나). 하나로 못 정하면 ValueError.

    글자 인식은 '화천초등학교'를 '화전초들학교'로 읽기도 한다. '초등학교'는 어느 학교나 같으니 앞의 고유한 이름만 비교하고,
    똑같이 읽힌 줄이 없을 때만 비슷한 줄을 고른다(그때는 False — 화면에서 학교를 꼭 확인).
    """
    rows: dict[int, str] = {}
    for y, text in lines:
        rows[y // row_h] = rows.get(y // row_h, "") + norm(text)
    named = {i: t for i, t in rows.items() if close_to(t, name) >= .66}
    exact = [i for i, t in named.items() if norm(school) in t]
    if len(exact) == 1:
        return exact[0], True
    stem = re.sub(r"(초등|중|고등|초|고)?학교$", "", norm(school)) or norm(school)
    near = sorted(((close_to(t.split(")")[-1], stem), i) for i, t in named.items()), reverse=True)
    if exact or not near or near[0][0] < .5 or (len(near) > 1 and near[0][0] - near[1][0] < .3):
        raise ValueError(f"이름·학교가 맞는 줄을 하나로 못 정함 — 화면을 보고 정하세요. 읽은 줄: {[rows[k] for k in sorted(rows)]}")
    return near[0][1], False


def header_ok(header: str, names: list[str]) -> bool:
    """받는 사람 칸에 보낼 사람이 모두 있고, 그 밖의 사람은 없는가('교사(초등)' 같은 직함 뒤 괄호 학교로 사람 수를 셈)."""
    h = norm(header)
    return all(close_to(h, n) >= .66 for n in names) and len(re.findall(r"학교", h)) <= len(names)


def body_key(text: str) -> str:
    """첨부 자리·줄바꿈 차이는 무시하고 글만 비교."""
    return hashlib.sha256(re.sub(r"[\s\ufffc]+", "", text or "").encode("utf-8")).hexdigest()


# ──────────────────────────── 윈도우 ────────────────────────────

def folder() -> pathlib.Path:
    p = pathlib.Path(data_dir("admin-gbetalk")) / "send_note"
    p.mkdir(parents=True, exist_ok=True)
    return p


def tops(title: str | None = None, cls: str | None = None) -> list[int]:
    """지비톡 프로세스의 보이는 최상위 창."""
    import psutil
    import win32gui
    import win32process
    out: list[int] = []

    def visit(h, _):
        try:
            if win32gui.IsWindowVisible(h) and (title is None or win32gui.GetWindowText(h) == title) \
                    and (cls is None or win32gui.GetClassName(h) == cls) \
                    and "Messenger" in psutil.Process(win32process.GetWindowThreadProcessId(h)[1]).name():
                out.append(h)
        except Exception:      # 그 사이 닫힌 창
            pass
        return True
    win32gui.EnumWindows(visit, None)
    return out


def kids(h: int, cid: int | None = None, cls: str | None = None, text: str | None = None) -> list[int]:
    import win32gui
    out: list[int] = []

    def visit(c, _):
        if (cid is None or win32gui.GetDlgCtrlID(c) == cid) and (cls is None or win32gui.GetClassName(c) == cls) \
                and (text is None or win32gui.GetWindowText(c) == text):
            out.append(c)
        return True
    win32gui.EnumChildWindows(h, visit, None)
    return out


def one(h: int, what: str, **kw) -> int:
    k = kids(h, **kw)
    if not k:
        raise SystemExit(f"'{what}' 를 찾지 못했습니다 — 지비톡 화면이 바뀌었는지 보세요.")
    return k[0]


def post(h: int, msg: int, w: int = 0, l: int = 0) -> None:
    ctypes.windll.user32.PostMessageW(ctypes.c_void_p(h), msg, ctypes.c_void_p(w), ctypes.c_void_p(l))


def tap(h: int, x: int, y: int) -> None:
    """마우스를 움직이지 않고 창 안 (x, y) 를 누름. 이동 뒤 잠깐 쉬어야 먹는다."""
    l = (y << 16) | x
    post(h, 0x200, 0, l); time.sleep(.12)
    post(h, 0x201, 1, l); time.sleep(.08)
    post(h, 0x202, 0, l); time.sleep(.2)


def set_text(h: int, text: str) -> None:
    f = ctypes.windll.user32.SendMessageW
    f(ctypes.c_void_p(h), WM_SETTEXT, None, ctypes.c_wchar_p(text))


def wait(fn, sec: float = 6, every: float = .2):
    end = time.time() + sec
    while time.time() < end:
        r = fn()
        if r:
            return r
        time.sleep(every)
    return None


def shot(h: int):
    import win32gui
    import win32ui
    from PIL import Image
    l, t, r, b = win32gui.GetWindowRect(h)
    hdc = win32gui.GetWindowDC(h)
    dc = win32ui.CreateDCFromHandle(hdc)
    mem = dc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(dc, r - l, b - t)
    mem.SelectObject(bmp)
    ctypes.windll.user32.PrintWindow(h, mem.GetSafeHdc(), 2)
    im = Image.frombuffer("RGB", (r - l, b - t), bmp.GetBitmapBits(True), "raw", "BGRX", 0, 1).copy()
    win32gui.DeleteObject(bmp.GetHandle())
    mem.DeleteDC()
    dc.DeleteDC()
    win32gui.ReleaseDC(h, hdc)
    return im


def ocr(im, scale: int = 3) -> list[tuple[int, str]]:
    f = folder() / "ocr.png"
    im.resize((im.width * scale, im.height * scale)).save(f)
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(OCR_PS1), "-Path", str(f)],
                       capture_output=True, text=True, encoding="utf-8", timeout=40, creationflags=0x08000000)
    f.unlink(missing_ok=True)
    out = []
    for ln in r.stdout.splitlines():
        y, _, t = ln.partition("\t")
        if y.isdigit():
            out.append((int(y) // scale, t))
    return out


def crop_child(win: int, child: int):
    """창 그림에서 자식 칸 부분만."""
    import win32gui
    L, T, _, _ = win32gui.GetWindowRect(win)
    l, t, r, b = win32gui.GetWindowRect(child)
    return shot(win).crop((l - L, t - T, r - L, b - T))


def body_edit(note: int) -> int:
    return one(note, "본문 칸", cid=1022, cls="RICHEDIT50W")


def read_body(note: int) -> str:
    from quick_save import _read_edit
    return _read_edit(body_edit(note)) or ""


def header_text(note: int) -> str:
    return " ".join(t for _, t in ocr(crop_child(note, one(note, "받는 사람 칸", text="UserNameList"))))


# ──────────────────────────── 채우기 ────────────────────────────

def add_person(note: int, name: str, school: str) -> None:
    import win32gui
    post(one(note, "사용자 추가", cid=1005, cls="Button"), BM_CLICK)
    dlg = wait(lambda: tops("사용자 추가"))
    if not dlg:
        raise SystemExit("'사용자 추가' 창이 열리지 않았습니다.")
    d = dlg[0]
    try:
        time.sleep(.4)
        tap(one(d, "사용자 추가 화면", cls="USkinView"), 386, 53)                       # '검색' 탭
        if not wait(lambda: kids(d, cid=1005, cls="Button")):
            raise SystemExit("'검색' 탭이 열리지 않았습니다.")
        width = lambda h: win32gui.GetWindowRect(h)[2] - win32gui.GetWindowRect(h)[0]
        edit = max(kids(d, cls="UltariChildEdit"), key=width)                           # 넓은 쪽이 검색어, 좁은 쪽은 '이름' 고르기
        tap(edit, 5, 5)
        for ch in name:
            post(edit, WM_CHAR, ord(ch), 1); time.sleep(.06)
        time.sleep(.3)
        post(one(d, "검색 단추", cid=1005, cls="Button"), BM_CLICK)
        lst = one(d, "검색 결과", text="검색 결과 리스트")
        wait(lambda: ocr(crop_child(d, lst)), 8, .5)
        for scale in (3, 4, 2):                                                         # 크기를 바꾸면 똑똑히 읽힐 때가 있다
            row, sure = pick_row(ocr(crop_child(d, lst), scale), name, school)
            if sure:
                break
        if not sure:
            print(f"⚠ {name}: 학교 이름이 흐리게 읽혔습니다 — before_send.png 에서 학교를 꼭 확인하세요.")
        w = width(lst)
        tap(lst, w - 19, ROW_H * row + ROW_H // 2)                                      # 오른쪽 동그라미
        time.sleep(.5)
        chosen = " ".join(t for _, t in ocr(crop_child(d, one(d, "선택된 사람", text="선택된 사용자 리스트"))))
        if close_to(chosen, name) < .66:
            raise SystemExit(f"고른 사람이 오른쪽 칸에 안 보입니다(읽은 글: {chosen!r}).")
        post(one(d, "확인", cid=1001, cls="Button"), BM_CLICK)
        if not wait(lambda: not tops("사용자 추가")):
            raise SystemExit("'사용자 추가' 창이 닫히지 않았습니다.")
    except BaseException:
        if d in tops("사용자 추가"):
            post(one(d, "취소", cid=1002, cls="Button"), BM_CLICK)
        raise


def attach(note: int, path: pathlib.Path) -> None:
    before = len(read_body(note))
    post(one(note, "파일첨부", cid=1014, cls="Button"), BM_CLICK)
    dlg = wait(lambda: tops("열기", "#32770"))
    if not dlg:
        raise SystemExit("파일 고르기 창이 열리지 않았습니다.")
    d = dlg[0]
    time.sleep(.5)
    set_text(one(d, "파일 이름 칸", cid=1148, cls="Edit"), str(path)); time.sleep(.3)
    post(one(d, "열기 단추", cid=1, cls="Button"), BM_CLICK)
    if not wait(lambda: d not in tops(), 8):
        raise SystemExit(f"파일이 안 붙었습니다: {path.name}")
    if not wait(lambda: len(read_body(note)) > before, 8):
        raise SystemExit(f"첨부가 본문에 안 보입니다: {path.name}")
    time.sleep(.5)


def close_note(note: int) -> None:
    import win32gui
    if win32gui.IsWindow(note):
        post(one(note, "취소", cid=1021, cls="Button"), BM_CLICK)


def cmd_fill(a) -> int:
    school = a.school or os.environ.get("ADMIN_GBETALK__SCHOOL", "")
    if not school:
        raise SystemExit("--school 이 필요합니다(이름이 같은 다른 학교 선생님을 거르려고).")
    body = (pathlib.Path(a.body_file).read_text(encoding="utf-8-sig") if a.body_file else a.body or "").strip()
    if not body:
        raise SystemExit("--body 나 --body-file 이 필요합니다.")
    files = [pathlib.Path(f).resolve() for f in a.attach or []]
    for f in files:
        if not f.is_file():
            raise SystemExit(f"파일이 없습니다: {f}")
    main_ = tops(cls="@Messenger7_MainWnd")
    if not main_:
        raise SystemExit("지비톡 메인 창이 안 보입니다. 지비톡을 켜고(트레이에서 열고) 다시 하세요.")
    pencil = tops("쪽지쓰기")                 # 연필 단추는 메인 창의 자식이 아니라 따로 떠 있는 창
    if not pencil:
        raise SystemExit("연필(쪽지쓰기) 단추가 안 보입니다. 지비톡 메인 창에서 '쪽지' 탭을 열어 두고 다시 하세요.")
    before = set(tops("쪽지 쓰기"))
    tap(pencil[0], 30, 30)
    new = wait(lambda: [h for h in tops("쪽지 쓰기") if h not in before])
    if not new:
        raise SystemExit("'쪽지 쓰기' 창이 열리지 않았습니다.")
    note = new[0]
    try:
        time.sleep(.6)
        set_text(body_edit(note), body.replace("\r\n", "\n").replace("\n", "\r\n"))
        for name in a.to:
            add_person(note, name, school)
        for f in files:
            attach(note, f)
        head = header_text(note)
        if not header_ok(head, a.to):
            raise SystemExit(f"받는 사람 칸이 다릅니다(읽은 글: {head!r}).")
        text = read_body(note)
        if body_key(body) not in (body_key(text), body_key(text[-len(body) - 20:])) and norm(body) not in norm(text):
            raise SystemExit("본문이 넣은 글과 다릅니다.")
    except BaseException:
        shot(note).save(folder() / "failed.png")
        close_note(note)
        print(f"멈춤 — 보내지 않고 창을 닫았습니다. 화면: {folder() / 'failed.png'}")
        raise
    png = folder() / "before_send.png"
    shot(note).save(png)
    (folder() / "state.json").write_text(json.dumps({
        "hwnd": note, "to": a.to, "school": school, "files": [str(f) for f in files],
        "body_key": body_key(text), "body": body, "at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"채움 — 받는 사람 {', '.join(a.to)}({school}) · 첨부 {len(files)}개. 아직 보내지 않았습니다.")
    print(f"화면 확인: {png}\n보내기: python send_note.py send --confirm {CONFIRM}")
    return 0


def load_state() -> dict:
    f = folder() / "state.json"
    if not f.is_file():
        raise SystemExit("채워 둔 쪽지가 없습니다. 먼저 fill 을 하세요.")
    s = json.loads(f.read_text(encoding="utf-8"))
    if s["hwnd"] not in tops("쪽지 쓰기"):
        raise SystemExit("채워 둔 쪽지 창이 닫혔습니다. fill 부터 다시 하세요.")
    return s


def cmd_send(a) -> int:
    if a.confirm != CONFIRM:
        raise SystemExit(f"보내려면 --confirm {CONFIRM}")
    s = load_state()
    note = s["hwnd"]
    if body_key(read_body(note)) != s["body_key"]:
        raise SystemExit("채운 뒤 글이 바뀌었습니다. 화면을 보고 fill 부터 다시 하세요.")
    head = header_text(note)
    if not header_ok(head, s["to"]):
        raise SystemExit(f"받는 사람 칸이 바뀌었습니다(읽은 글: {head!r}).")
    before = set(tops())
    post(one(note, "전송", cid=1020, cls="Button"), BM_CLICK)
    if not wait(lambda: note not in tops(), 20):
        shot(note).save(folder() / "failed.png")
        raise SystemExit(f"[전송] 뒤에도 창이 안 닫혔습니다. 새 창 {[h for h in tops() if h not in before]} · {folder() / 'failed.png'}")
    (folder() / "state.json").unlink(missing_ok=True)
    with open(folder() / "sent_log.jsonl", "a", encoding="utf-8") as fp:
        fp.write(json.dumps({k: s[k] for k in ("to", "school", "files", "body")}
                            | {"sent_at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")
    m = tops(cls="@Messenger7_MainWnd")[0]
    tab = one(m, "쪽지 탭", text="쪽지 탭")
    tap(tab, 138, 13); time.sleep(1.5)
    shot(m).save(folder() / "after_send.png")
    top = "".join(t for y, t in ocr(crop_child(m, one(m, "보낸쪽지 목록", text="수신함 목록"))) if y < 52)
    tap(tab, 45, 13)                                                                     # 받은쪽지 탭으로 되돌림
    ok = any(close_to(top, n) >= .66 for n in s["to"])
    print(("보냄 — 보낸쪽지 맨 위에 있음: " if ok else "보냄(창 닫힘). 보낸쪽지 맨 위 이름은 못 읽음 — after_send.png 를 보세요: ") + top)
    return 0


def cmd_cancel(_a) -> int:
    s = load_state()
    close_note(s["hwnd"])
    (folder() / "state.json").unlink(missing_ok=True)
    print("보내지 않고 닫았습니다.")
    return 0


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fill")
    f.add_argument("--to", action="append", required=True)
    f.add_argument("--school")
    f.add_argument("--body"); f.add_argument("--body-file")
    f.add_argument("--attach", nargs="*")
    s = sub.add_parser("send"); s.add_argument("--confirm", default="")
    sub.add_parser("cancel")
    a = ap.parse_args(argv)
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)      # 좌표를 화면 배율과 상관없이 실제 픽셀로
    except Exception:
        pass
    return {"fill": cmd_fill, "send": cmd_send, "cancel": cmd_cancel}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
