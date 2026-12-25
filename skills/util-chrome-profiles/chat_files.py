"""claude.ai 대화·프로젝트에서 만든 파일을 찾아 내려받기 (ISSUE-245).

선생님 2026-12-25 "크롬 열어서 검색해서 받아줘 이런것 나중에 또 할수도 있을거야".

    python chat_files.py list <계정> --project <이름> [--chat <대화 이름 낱말>]
    python chat_files.py get  <계정> <파일 낱말 …> --project <이름> [--chat <낱말>] [--to <폴더>]

<계정> 은 `python chrome_profiles.py --check` 에 나오는 프로필 이름·폴더·이메일의 일부. 그 계정의 창이 열려 있고
claude.ai 탭이 앞 탭이어야 한다(왼쪽 띠나 프로젝트 화면의 링크를 눌러 다닌다). 손을 20초 뗐을 때만 누르고 쓰던 창으로 되돌린다.
같은 이름 파일이 여러 대화에 있으면 가장 최근 대화 것을 받는다(목록이 최근 순). 있는 파일은 덮어쓰지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

IDLE = 20.0           # 시킨 일은 20초 손을 뗐을 때만 누른다(매니저 QUIET_IDLE 과 같게, KNOWHOW 3절)
IDLE_LIMIT = 1800.0   # 이만큼 기다려도 계속 쓰시면 그만둔다
OLDER = "이전 메시지 불러오기"
DOWNLOAD = " 다운로드"
SIDEBAR_END = "사이드바 크기 조정"
PARTIAL = (".crdownload", ".tmp")


# ── 화면 없이 시험할 수 있는 것 ─────────────────────────────

def key(text: str) -> str:
    """파일 이름 견주기 — 화면은 밑줄을 빈칸으로 보이고 확장자를 뗀다('일선관료제 정리' = '일선관료제_정리.md')."""
    text = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", text.strip())
    return re.sub(r"[\s_]+", "", text).lower()


def file_names(controls) -> list[str]:
    """대화 화면의 '<이름> 다운로드' 단추 이름들(왼쪽 띠의 '앱 및 확장 프로그램 다운로드'는 링크라 빠진다)."""
    out: list[str] = []
    for c in controls:
        if c.ControlTypeName == "ButtonControl" and c.Name.endswith(DOWNLOAD):
            name = c.Name[: -len(DOWNLOAD)].strip()
            if name and name not in out:
                out.append(name)
    return out


def wanted(names: list[str], words: list[str]) -> list[str]:
    return [n for n in names if any(key(w) in key(n) for w in words)]


def main_part(controls) -> list:
    """왼쪽 띠를 뺀 본문 — 띠에도 같은 이름의 링크·단추가 있다."""
    for i, c in enumerate(controls):
        if c.Name.startswith(SIDEBAR_END):
            return controls[i:]
    return list(controls)


def new_file(before: dict[str, float], folder: Path) -> Path | None:
    """받기 전 목록과 견주어 새로 생겼거나 새로 쓰인 파일. 받는 중(.crdownload)은 아직."""
    found = [p for p in folder.iterdir() if p.is_file() and not p.name.lower().endswith(PARTIAL)
             and before.get(p.name) != p.stat().st_mtime]
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def listing(folder: Path) -> dict[str, float]:
    return {p.name: p.stat().st_mtime for p in folder.iterdir() if p.is_file()}


def download_dir(prefs: dict, home: Path) -> Path:
    """Chrome 이 받는 폴더 — 프로필마다 다르다(창수 프로필은 D:\\Downloads)."""
    for section in ("download", "savefile"):
        path = (prefs.get(section) or {}).get("default_directory")
        if path and Path(path).is_dir():
            return Path(path)
    return home / "Downloads"


def place(src: Path, folder: Path) -> Path:
    """받은 파일을 folder 로 복사. 이미 있으면 덮어쓰지 않고 그대로 둔다(내용이 다르면 '(새로 받음)'을 붙임)."""
    folder.mkdir(parents=True, exist_ok=True)
    name = re.sub(r" \(\d+\)(?=\.[^.]+$)", "", src.name)   # 같은 이름을 또 받으면 Chrome 이 붙이는 ' (1)'
    dest = folder / name
    if dest.exists():
        if dest.read_bytes() == src.read_bytes():
            return dest
        dest = folder / f"{dest.stem} (새로 받음 {time.strftime('%m-%d %H%M%S')}){dest.suffix}"
    shutil.copy2(src, dest)
    return dest


# ── 창 다루기 ───────────────────────────────────────────────

class Window:
    def __init__(self, hwnd: int):
        import uiautomation as auto

        import chrome_profiles as cp
        import uia_fast
        self.auto, self.cp, self.fast, self.hwnd = auto, cp, uia_fast, hwnd

    def read(self) -> list:
        for _ in range(4):
            try:
                return self.fast.read_controls(self.auto.ControlFromHandle(self.hwnd))
            except Exception:   # 페이지가 바뀌는 중(COMError) — 다시 읽을 신호
                time.sleep(0.5)
        return []

    def url(self, controls=None) -> str:
        return next((c.url for c in (controls or self.read())
                     if c.ControlTypeName == "DocumentControl" and c.url.startswith("http")), "")

    def press(self, control) -> None:
        """손을 뗐을 때 누르고 쓰던 창으로 되돌린다 — Invoke 는 Chrome 이 그 창을 앞으로 가져온다(KNOWHOW 3절)."""
        start = time.monotonic()
        end, told = start + IDLE_LIMIT, False
        while self.cp.user_idle_seconds() < IDLE:
            if not told and time.monotonic() - start > 25:   # 말없이 있으면 멈춘 것처럼 보인다(첫 시험에서 그랬음)
                told = True
                print("  … PC 를 쓰고 계셔서 기다리는 중(손을 20초 떼시면 이어 갑니다)", flush=True)
            if time.monotonic() > end:
                raise SystemExit("계속 PC 를 쓰고 계셔서 멈췄습니다 — 잠깐 손을 뗄 때 다시 돌려 주세요.")
            time.sleep(0.3)
        previous = self.cp.win32gui.GetForegroundWindow()
        try:
            control.GetPattern(self.auto.PatternId.InvokePattern).Invoke()
        finally:
            for _ in range(5):   # 앞으로 나오는 것이 조금 늦을 때도 있다
                self.cp.keep_foreground(previous)
                time.sleep(0.1)

    def link(self, control) -> str:
        try:
            return control.GetPattern(self.auto.PatternId.ValuePattern).Value or ""
        except Exception:
            return ""

    def follow(self, address: str, seconds: float = 25.0) -> list:
        """화면에 있는 그 주소의 링크를 눌러 간다. 끝까지 뜬 컨트롤을 돌려준다(못 가면 빈 목록)."""
        controls = self.read()
        if address not in self.url(controls):
            target = next((c for c in controls if c.ControlTypeName == "HyperlinkControl"
                           and self.link(c).split("?")[0].endswith(address)), None)
            if target is None:
                return []
            self.press(target)
        return self.settle(address, seconds)

    def settle(self, address: str, seconds: float = 25.0) -> list:
        """주소가 맞고 컨트롤 수가 두 번 이어 같을 때까지(덜 그려진 화면을 읽지 않게)."""
        end, last = time.monotonic() + seconds, -1
        while time.monotonic() < end:
            controls = self.read()
            if address in self.url(controls) and len(controls) == last:
                return controls
            last = len(controls) if address in self.url(controls) else -1
            time.sleep(0.8)
        return []


def find_window(who: str) -> tuple[int, str, str]:
    """(창, 프로필 폴더, 이름). 하나로 안 정해지면 멈춘다."""
    import dashboard
    state = dashboard._call(dashboard.read_info(), "GET", "/api/state")
    cards = [c for g in state.get("groups", []) for c in g.get("cards", [])]
    hit = [c for c in cards if who.lower() in " ".join(str(c.get(k, "")) for k in ("name", "sid", "key")).lower()]
    exact = [c for c in hit if who in (c.get("name"), c.get("key"))]
    hit = exact or hit
    if len(hit) != 1:
        raise SystemExit(f"'{who}' 에 맞는 프로필이 {len(hit)}개입니다: " + ", ".join(f"{c.get('name')}({c.get('key')})" for c in hit[:8]))
    if not hit[0].get("hwnd"):
        raise SystemExit(f"{hit[0].get('name')} 창이 닫혀 있습니다 — 먼저 여세요.")
    return int(hit[0]["hwnd"]), str(hit[0]["key"]), str(hit[0].get("name"))


def chats_of(win: Window, project: str) -> tuple[str, list[tuple[str, str]]]:
    """(프로젝트 주소 끝, [(대화 이름, 주소 끝)] 최근 순)."""
    controls = win.read()
    home = next((win.link(c) for c in controls if c.ControlTypeName == "HyperlinkControl"
                 and project in c.Name and "/project/" in win.link(c)), "")
    if not home:
        raise SystemExit(f"왼쪽 띠에 '{project}' 프로젝트가 안 보입니다 — 그 창에서 프로젝트를 고정하거나 claude.ai 탭을 앞에 두세요.")
    home = "/project/" + home.split("/project/")[1].split("?")[0]
    page = win.follow(home)
    out: list[tuple[str, str]] = []
    for c in main_part(page):
        if c.ControlTypeName == "HyperlinkControl":
            m = re.search(r"/chat/[0-9a-f-]{36}", win.link(c))
            if m and c.Name.strip() and m.group(0) not in [u for _, u in out]:
                out.append((c.Name.strip(), m.group(0)))
    return home, out


def whole_chat(win: Window, address: str, limit: int = 40) -> list:
    """그 대화를 열고 '이전 메시지 불러오기'가 없어질 때까지 불러온다."""
    controls = win.follow(address)
    for _ in range(limit):
        older = next((c for c in controls if c.ControlTypeName == "ButtonControl" and c.Name == OLDER), None)
        if older is None:
            break
        win.press(older)
        time.sleep(1.0)
        controls = win.settle(address)
    return controls


def fetch(win: Window, name: str, folder: Path, seconds: float = 25.0) -> Path | None:
    button = next((c for c in reversed(win.read()) if c.ControlTypeName == "ButtonControl" and c.Name == name + DOWNLOAD), None)
    if button is None:
        return None
    before = listing(folder)
    win.press(button)
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = new_file(before, folder)
        if got and key(name) in key(re.sub(r" \(\d+\)(?=\.[^.]+$)", "", got.name)):
            return got
        time.sleep(0.4)
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="claude.ai 프로젝트 대화에서 만든 파일 찾기·받기")
    ap.add_argument("what", choices=("list", "get"))
    ap.add_argument("who")
    ap.add_argument("words", nargs="*", help="get: 받을 파일 이름 낱말(여러 개)")
    ap.add_argument("--project", required=True)
    ap.add_argument("--chat", default="", help="이 낱말이 든 대화만")
    ap.add_argument("--to", help="받은 뒤 복사해 둘 폴더")
    args = ap.parse_args(argv)
    if args.what == "get" and not args.words:
        ap.error("받을 파일 이름 낱말을 적으세요")

    hwnd, folder_key, label = find_window(args.who)
    win = Window(hwnd)
    prefs_path = Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/User Data" / folder_key / "Preferences"
    prefs = json.loads(prefs_path.read_text(encoding="utf-8")) if prefs_path.exists() else {}
    folder = download_dir(prefs, Path.home())
    home, chats = chats_of(win, args.project)
    chats = [c for c in chats if args.chat in c[0]]
    print(f"{label} · {args.project} · 대화 {len(chats)}개", flush=True)
    left = list(args.words)
    for title, address in chats:
        controls = whole_chat(win, address)
        if not controls:
            print(f"- {title}: 못 열었습니다", flush=True)
            continue
        names = file_names(main_part(controls))
        print(f"- {title}: " + (", ".join(names) or "파일 없음"), flush=True)
        for name in wanted(names, left) if args.what == "get" else []:
            got = fetch(win, name, folder)
            if got is None:
                print(f"  ✖ {name}: 받지 못했습니다", flush=True)
                continue
            done = place(got, Path(args.to)) if args.to else got
            print(f"  ✔ {name} → {done}", flush=True)
            left = [w for w in left if key(w) not in key(name)]
        if args.what == "get" and not left:
            break
        win.follow(home)
    if args.what == "get" and left:
        print("못 찾은 것: " + ", ".join(left))
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
