# -*- coding: utf-8 -*-
"""지비톡 대화방 — 읽기(read) · 받은 파일 저장(save) · 올리기(post). 쪽지는 send_note.py.

  python chat_room.py read --room "3학년" [--pages 6]     (최근 대화를 위로 6화면쯤 이어 붙여 그림으로)
  python chat_room.py save --room "3학년" [--pages 1]     (최근 화면에서 아직 '저장' 안 한 받은 파일을 모두 저장)
  python chat_room.py post --room "3학년" --body-file 글.txt [--attach 파일 ...] [--confirm SEND_CHAT]
                                                         (파일 → 글 순서로 올림. --confirm 이 없으면 방·참여자·글만 보여 줌)

- 그 대화방 창이 열려 있어야 한다(가려져 있어도 되고, 최소화는 안 됨). --room 은 창 제목 [ ] 안 방 이름의 일부.
- 마우스·키보드·클립보드를 쓰지 않는다(send_note.py 의 창 다루기를 그대로 씀).
- 대화 글은 화면에 그려진 그림이라 글자로 안 읽힌다 → read 는 그림(data_dir()/send_note/chat_NN.png)을 남기고, Claude 가 그림을 본다.
- 대화 그림·올린 기록에는 학생 이름이 있을 수 있다 → 이 PC 에만 두고 저장소에 넣지 않는다.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import pathlib
import re
import sys
import time
from datetime import datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import send_note as sn  # noqa: E402

TICKS = 6            # 한 번에 굴리는 칸 수(한 칸 ≈ 54px, 화면 약 505px → 겹치는 곳이 남아 이어 붙일 수 있음)
PAGE_H = 1500        # 이어 붙인 그림을 자르는 높이


# ──────────────────────────── 판단 (윈도우 없이 시험 가능) ────────────────────────────

def pick_room(titles: list[tuple[int, str]], room: str) -> tuple[int, str]:
    """창 제목 '(5명) [방 이름] 참여자…' 에서 [방 이름] 에 room 이 든 방 하나. 여럿·없음이면 ValueError."""
    hits = [(h, t) for h, t in titles if sn.norm(room) in sn.norm("".join(re.findall(r"\[(.*?)\]", t)))]
    if len(hits) != 1:
        raise ValueError(f"'{room}' 대화방이 {len(hits)}개 — 지비톡에서 그 대화방 창 하나만 열어 두세요.")
    return hits[0]


def shift(upper, lower, side: int = 20, least: int = 40) -> int | None:
    """위 화면과 아래 화면(numpy)이 몇 줄 어긋나 겹치는지. 같으면 0, 겹침을 못 찾으면 None. 오른쪽 스크롤 막대는 빼고 본다."""
    a, b = upper[:, side:-side - 5].astype(int), lower[:, side:-side - 5].astype(int)
    h = len(a)
    for s in range(0, h - least):
        if abs(a[s:] - b[:h - s]).mean() < 1.0:
            return s
    return None


def save_links(lines: list[tuple[int, str]]) -> list[int]:
    """OCR 줄에서 '저장 | 다른 이름으로 저장 | 실행' 줄의 y (받은 뒤 아직 저장 안 한 파일). 저장한 파일은 '실행 | 폴더열기'."""
    return [y for y, t in lines if "이름으로" in sn.norm(t)]


def is_received(im, y: int) -> bool:
    """그 줄이 왼쪽(받은 파일)인가. 내가 올린 파일(오른쪽)도 원본을 고치면 '저장'이 다시 생기는데, 그쪽은 x 82~150 이 비어 있다."""
    strip = im.convert("L").crop((82, max(0, y), 150, min(im.height, y + 16)))
    return strip.getextrema()[0] < 90


def already_sent_message(reason: str, posted_files: list[Path]) -> str:
    files_text = ", ".join(path.name for path in posted_files) or "없음"
    return f"이미 올라갔습니다. 다시 올리지 마세요. 까닭: {reason} 이미 올라간 파일: {files_text}"


# ──────────────────────────── 윈도우 ────────────────────────────

def room_window(room: str) -> tuple[int, str]:
    import win32gui
    h, title = pick_room([(w, win32gui.GetWindowText(w)) for w in sn.tops(cls="@Messenger7_Wnd")], room)
    if win32gui.IsIconic(h):
        raise SystemExit("대화방 창이 최소화돼 있습니다. 창을 띄워 두고 다시 하세요(가려져 있는 것은 괜찮음).")
    return h, title


def talk_list(h: int) -> int:
    return sn.one(h, "대화 목록", cls="UltariListScrollView", text="대화")


def wheel(lst: int, ticks: int) -> None:
    """+ 위로, - 아래로."""
    import win32gui
    l, t, r, b = win32gui.GetWindowRect(lst)
    for _ in range(abs(ticks)):
        sn.post(lst, 0x020A, ((120 if ticks > 0 else -120) & 0xFFFF) << 16, (((t + b) // 2) << 16) | ((l + r) // 2))
        time.sleep(.03)
    time.sleep(.25)


def to_bottom(h: int, lst: int) -> None:
    last = None
    for _ in range(60):
        now = sn.crop_child(h, lst).tobytes()
        if now == last:
            return
        last = now
        wheel(lst, -40)


def cmd_read(a) -> int:
    import numpy as np
    from PIL import Image
    h, title = room_window(a.room)
    lst = talk_list(h)
    to_bottom(h, lst)
    grab = lambda: np.array(sn.crop_child(h, lst))
    cur = grab()
    parts, want, got, gaps = [cur], a.pages * len(cur), len(cur), 0
    while got < want:
        wheel(lst, TICKS)
        up = grab()
        s = shift(up, cur)
        if s == 0:
            break                         # 맨 위
        if s is None:
            s, gaps = len(up), gaps + 1
        parts.append(up[:s])
        got, cur = got + s, up
    to_bottom(h, lst)
    im = Image.fromarray(np.vstack(parts[::-1]))
    for old in sn.folder().glob("chat_*.png"):
        old.unlink()
    print(f"대화방: {title}" + (f" · ⚠ 못 이은 곳 {gaps}군데(사진·움직이는 그림 때문일 수 있음)" if gaps else ""))
    for k, y in enumerate(range(0, im.height, PAGE_H)):
        f = sn.folder() / f"chat_{k:02d}.png"
        im.crop((0, y, im.width, min(im.height, y + PAGE_H))).save(f)
        print(f)
    return 0


def cmd_save(a) -> int:
    h, title = room_window(a.room)
    lst = talk_list(h)
    box = pathlib.Path.home() / "Documents" / "GBee TALK" / "Talk 받은 파일"
    names = lambda: {p.name for p in box.iterdir() if p.is_file()}
    print(f"대화방: {title}")
    to_bottom(h, lst)
    saved: list[str] = []
    for page in range(a.pages):
        if page:
            wheel(lst, TICKS)
        for _ in range(20):               # 누를 때마다 화면이 바뀔 수 있어 다시 읽는다
            im = sn.crop_child(h, lst)
            ys = [y for y in save_links(sn.ocr(im)) if is_received(im, y)]
            if not ys:
                break
            before = names()
            sn.tap(lst, 95, ys[0] + 6)
            new = sn.wait(lambda: names() - before, 15)
            if not new:
                raise SystemExit("[저장]을 눌렀지만 새 파일이 안 생겼습니다. 화면을 보세요.")
            saved += sorted(new)
            time.sleep(.8)
    to_bottom(h, lst)
    print("\n".join(f"저장: {box / n}" for n in saved) or "새로 저장할 파일이 없습니다.")
    return 0


def cmd_post(a) -> int:
    import win32gui
    h, title = room_window(a.room)
    body = (pathlib.Path(a.body_file).read_text(encoding="utf-8-sig") if a.body_file else a.body or "").strip()
    files = [pathlib.Path(f).resolve() for f in a.attach or []]
    for f in files:
        if not f.is_file():
            raise SystemExit(f"파일이 없습니다: {f}")
    if not body and not files:
        raise SystemExit("올릴 글이나 파일이 없습니다.")
    print(f"대화방: {title}\n글: {body}\n파일: {[f.name for f in files]}")
    if a.confirm != "SEND_CHAT":
        print("아직 올리지 않았습니다. 올리려면 --confirm SEND_CHAT")
        return 0
    edit = sn.one(h, "대화 입력 칸", cid=1356, cls="RICHEDIT50W")
    typed = lambda: ctypes.windll.user32.SendMessageW(ctypes.c_void_p(edit), 0x000E, None, None)   # WM_GETTEXTLENGTH
    from quick_save import _read_edit
    focus = lambda on: ctypes.windll.user32.SendMessageW(ctypes.c_void_p(edit), 7 if on else 8, None, None)
    if (_read_edit(edit) or "").strip() == "대화를 입력해주세요":          # 빈 칸 안내 글도 글로 들어 있다 → 초점 신호를 주면 사라짐
        focus(True); time.sleep(.3)
    if typed():
        raise SystemExit("대화 입력 칸에 쓰던 글이 있습니다. 비우고 다시 하세요.")
    posted_files: list[pathlib.Path] = []
    for f in files:
        before = set(sn.tops())
        try:
            sn.post(sn.one(h, "파일 전송", cid=1002, cls="Button"), sn.BM_CLICK)
            dlg = sn.wait(lambda: sn.tops("열기", "#32770"))
            if not dlg:
                raise SystemExit(f"파일 고르기 창이 안 열렸습니다({f.name} 부터 안 올림). 새 창: {[win32gui.GetWindowText(w) for w in sn.tops() if w not in before]}")
            d = dlg[0]
            time.sleep(.5)
            sn.set_text(sn.one(d, "파일 이름 칸", cid=1148, cls="Edit"), str(f)); time.sleep(.3)
            sn.post(sn.one(d, "열기 단추", cid=1, cls="Button"), sn.BM_CLICK)
            if not sn.wait(lambda: d not in sn.tops(), 8):
                raise SystemExit(f"파일 고르기 창이 안 닫혔습니다: {f.name}")
            time.sleep(2)
            extra = [w for w in sn.tops() if w not in before]
            if extra:
                sn.shot(extra[0]).save(sn.folder() / "failed.png")
                raise SystemExit(f"{f.name} 뒤에 확인 창이 떴습니다: {[win32gui.GetWindowText(w) for w in extra]} · {sn.folder() / 'failed.png'}")
        except SystemExit as exc:
            if posted_files:
                raise SystemExit(already_sent_message(str(exc), posted_files)) from exc
            raise
        except Exception as exc:
            if posted_files:
                raise SystemExit(already_sent_message(f"{f.name} 처리 중 오류: {exc}", posted_files)) from exc
            raise
        posted_files.append(f)
        print("올림:", f.name)
    if body:
        focus(True); time.sleep(.2)
        sn.set_text(edit, body.replace("\r\n", "\n").replace("\n", "\r\n")); time.sleep(.4)
        sn.post(sn.one(h, "전송", cid=1004, cls="Button"), sn.BM_CLICK)
        if not sn.wait(lambda: not typed(), 6):
            reason = "[전송] 뒤에도 글이 입력 칸에 남아 있습니다."
            if posted_files:
                raise SystemExit(already_sent_message(reason, posted_files))
            raise SystemExit(f"{reason} 글이 올라갔는지 화면을 확인하세요.")
        focus(False)
    try:
        with open(sn.folder() / "sent_log.jsonl", "a", encoding="utf-8") as fp:
            fp.write(json.dumps({"room": title, "files": [str(f) for f in posted_files], "body": body,
                                 "sent_at": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")
    except OSError as exc:
        raise SystemExit(already_sent_message(f"보낸 기록 저장 실패: {exc}", posted_files)) from exc
    try:
        time.sleep(1)
        sn.shot(h).save(sn.folder() / "after_chat.png")
    except Exception as exc:
        raise SystemExit(already_sent_message(f"보낸 뒤 화면 저장 실패: {exc}", posted_files)) from exc
    print(f"올림 — 화면 확인: {sn.folder() / 'after_chat.png'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sn.load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, pages in (("read", 6), ("save", 1)):
        c = sub.add_parser(name); c.add_argument("--room", required=True); c.add_argument("--pages", type=int, default=pages)
    c = sub.add_parser("post"); c.add_argument("--room", required=True); c.add_argument("--body"); c.add_argument("--body-file")
    c.add_argument("--attach", nargs="*"); c.add_argument("--confirm", default="")
    a = ap.parse_args(argv)
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    return {"read": cmd_read, "save": cmd_save, "post": cmd_post}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
