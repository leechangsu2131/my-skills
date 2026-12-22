"""지비톡 회신 기다리기: 쪽지를 보낸 뒤 "했어요" 답이 오면 알려 주고, 확인 한 번으로 다음 일을 Claude 에게 맡긴다.

    등록      python reply_watch.py add --to 김정선 --task "영어 10번 평어 들어왔으면 일괄저장까지 이어서"
              (등록하면 감시가 뒤에서 켜진다. 기다릴 것이 다 끝나면 저절로 꺼진다)
    목록      python reply_watch.py list
    취소      python reply_watch.py cancel <번호>
    다시 맡기기 python reply_watch.py act <번호>      ('나중에'를 눌렀던 것)
    한 번 보기 python reply_watch.py scan            (지금 열린 쪽지 창을 읽고 무엇이 맞는지만 출력 — 창·실행 없음)
    끄기      python reply_watch.py stop

어떻게 알아보나 (지비톡에는 키를 하나도 보내지 않는다 — quick_save 와 같은 이유)
  - 새 쪽지는 '받은 쪽지읽기' 창으로 뜬다. 5초마다 그 창들(과 '쪽지관리함' 미리보기)의 본문 칸을 UIA 로 읽기만 한다.
  - 회신이면 본문 아래에 '---- 원본메시지 ----' 와 내가 보낸 글이 붙는다 → --sent(보낸 글 일부)가 그 안에 있으면 확실.
  - 보낸 사람 이름은 그림이라 UIA 로 안 읽힌다 → 창이 최소화돼 있지 않으면 머리글을 윈도우 글자 인식(OCR)으로 읽어 --to 와 비교.
  - 둘 다 못 하면(최소화된 창): 회신이면서 '했어요' 류 말이 있을 때만 "보낸 사람 확인 못 함"으로 물어본다.
  - 답에 --done(기본: 했·완료·입력·넣었·마쳤·끝·됐·되었)이 있으면 확인 창, 없으면 "회신 왔어요" 알림만 하고 계속 기다린다.

맡기기 = 할 일(--task)과 쪽지 원문(회신이면 내가 보낸 글까지)을 지시 파일(runs/)로 쓰고
  · session(Claude 안에서 등록하면 기본): 기록에 '맡김(대화창)' 줄 → 등록한 Claude 대화창이 events.log 를 지켜보다 이어서 함
  · terminal(--hand terminal): 새 터미널 창에서 Claude Code 를 켜고 그 파일을 건넨다(맥락 없음, 터미널 첫 설정 필요)
  나이스 저장·발송 같은 일은 그 Claude 가 평소처럼 선생님께 다시 묻는다. --cmd 를 주면 Claude 대신 그 명령을 실행.
기록은 data_dir()/reply_watch/ (watches.json · events.log · matches.jsonl) — 쪽지 본문은 이 PC 에만 남는다.
"""
from __future__ import annotations

import argparse
import ctypes
import difflib
import hashlib
import json
import os
import pathlib
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents
                            if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir, load_env  # noqa: E402

SKILL_DIR = pathlib.Path(__file__).resolve().parent
REPO_DIR = SKILL_DIR.parent.parent
MUTEX_NAME = "Local\\my-skills-admin-gbetalk-reply-watch"
POLL_SEC = 5
DEFAULT_DONE = r"했|완료|입력|넣었|마쳤|끝났|끝냈|됐|되었|처리"
DEFAULT_DAYS = 3
QUOTE_RE = re.compile(r"-{3,}\s*원본\s*메시지\s*-{3,}")
READ_TITLES = ("받은 쪽지읽기", "쪽지관리함")
OCR_PS1 = SKILL_DIR / "scripts" / "ocr_lines.ps1"


# ──────────────────────────── 판단 (윈도우 없이 시험 가능) ────────────────────────────

def norm(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def split_reply(body: str) -> tuple[str, str]:
    """(답 부분, 원본메시지 부분). 회신이 아니면 원본 부분은 ''."""
    body = (body or "").replace("\r\n", "\n").replace("\r", "\n")
    m = QUOTE_RE.search(body)
    if not m:
        return body.strip(), ""
    return body[: m.start()].strip(), body[m.end():].strip()


def name_in(text: str, name: str, cutoff: float = 0.66) -> bool:
    """OCR 글자에 이름이 있나. 한글 OCR 은 '강경 실'처럼 띄우거나 한 글자를 틀리므로 공백을 빼고 비슷하면 맞음."""
    t, n = norm(text), norm(name)
    if not t or not n:
        return False
    if n in t:
        return True
    k = len(n)
    return any(difflib.SequenceMatcher(None, t[i:i + k], n).ratio() >= cutoff for i in range(0, max(1, len(t) - k + 1)))


def judge(watch: dict, body: str, sender_text: str | None) -> dict | None:
    """이 쪽지가 이 기다림의 답인가. 맞으면 {'how': 근거, 'done': bool, 'reply': 답 부분}, 아니면 None.
    sender_text 는 OCR 로 읽은 머리글(못 읽었으면 None)."""
    reply, quote = split_reply(body)
    done = bool(re.search(watch.get("done") or DEFAULT_DONE, reply, re.I))
    sent = norm(watch.get("sent", ""))[:40]
    if sent and quote and sent in norm(quote):
        return {"how": "내가 보낸 글에 단 회신", "done": done, "reply": reply}
    if watch.get("to") and sender_text and name_in(sender_text, watch["to"]):
        return {"how": f"보낸 사람 {watch['to']}(글자 인식)", "done": done, "reply": reply}
    kws = [k for k in (watch.get("keywords") or []) if k]
    if kws and any(k in reply for k in kws) and (sender_text is None or not watch.get("to")):
        return {"how": "열쇠말 " + "/".join(k for k in kws if k in reply), "done": done, "reply": reply}
    if sender_text is None and quote and done and not sent:
        return {"how": "회신인데 보낸 사람 확인 못 함(창이 최소화됨)", "done": done, "reply": reply, "unsure": True}
    return None


def build_prompt(watch: dict, body: str, hit: dict) -> str:
    reply, quote = split_reply(body)
    lines = [
        f"지비톡 회신 기다리기(admin-gbetalk reply_watch.py #{watch['id']})에서 맡긴 일이다.",
        f"- 기다린 사람: {watch.get('to') or '(지정 없음)'} / 알아본 근거: {hit['how']}",
        f"- 등록: {watch['created']}",
        "",
        "## 할 일",
        watch.get("task") or "아래 회신을 보고 이어서 할 일을 정리해 선생님께 보고하고, 필요한 일을 한다.",
        "",
        "## 받은 회신",
        reply or "(빈 답)",
    ]
    if quote:
        lines += ["", "## 원본메시지(선생님이 보낸 쪽지)", quote]
    lines += ["", "규칙: 저장소 CLAUDE.md 를 따른다. 나이스·에듀파인·발송처럼 바깥에 영향을 주는 실행은 선생님께 먼저 묻는다.",
              "답은 한국어로, 학생은 번호로만."]
    return "\n".join(lines)


# ──────────────────────────── 기다림 목록 ────────────────────────────

def folder() -> pathlib.Path:
    d = data_dir() / "reply_watch"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_watches() -> list[dict]:
    p = folder() / "watches.json"
    if not p.is_file():
        return []
    return json.loads(p.read_text(encoding="utf-8") or "[]")


def save_watches(ws: list[dict]) -> None:
    p = folder() / "watches.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(ws, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def expire(ws: list[dict], today: date | None = None) -> bool:
    today = today or date.today()
    changed = False
    for w in ws:
        if w["status"] == "waiting" and date.fromisoformat(w["expires"]) < today:
            w["status"], changed = "expired", True
    return changed


def waiting(ws: list[dict]) -> list[dict]:
    return [w for w in ws if w["status"] == "waiting"]


def log(msg: str) -> None:
    try:
        with open(folder() / "events.log", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
    except OSError:
        pass


# ──────────────────────────── 지비톡 읽기 (윈도우) ────────────────────────────

def read_windows() -> list[dict]:
    """열린 쪽지 창들: [{'hwnd', 'title', 'iconic', 'body'}]. 읽기만 한다."""
    import psutil
    import win32gui
    import win32process
    from quick_save import _find_body_edit, _read_edit

    out: list[dict] = []

    def visit(h, _):
        try:
            title = win32gui.GetWindowText(h)
            if title not in READ_TITLES or not win32gui.IsWindowVisible(h):
                return True
            if "Messenger" not in psutil.Process(win32process.GetWindowThreadProcessId(h)[1]).name():
                return True
            edit = _find_body_edit(h)
            body = _read_edit(edit) if edit else ""
            if body.strip():
                out.append({"hwnd": h, "title": title, "iconic": bool(win32gui.IsIconic(h)), "body": body})
        except Exception as e:  # 창이 그 사이 닫힘 등
            log(f"창 읽기 건너뜀: {e}")
        return True

    win32gui.EnumWindows(visit, None)
    return out


def sender_header(hwnd: int) -> str | None:
    """머리글(보낸 사람 줄)을 OCR 로. 최소화된 창·실패는 None. 받는 사람 목록·본문은 돌려주지 않는다."""
    import win32gui
    import win32ui
    from PIL import Image
    if win32gui.IsIconic(hwnd):
        return None
    try:
        l, t, r, b = win32gui.GetWindowRect(hwnd)
        w, h = r - l, min(b - t, 140)
        hdc = win32gui.GetWindowDC(hwnd)
        dc = win32ui.CreateDCFromHandle(hdc)
        mem = dc.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        bmp.CreateCompatibleBitmap(dc, r - l, b - t)
        mem.SelectObject(bmp)
        ctypes.windll.user32.PrintWindow(hwnd, mem.GetSafeHdc(), 2)  # PW_RENDERFULLCONTENT: 가려져 있어도
        info = bmp.GetInfo()
        im = Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]), bmp.GetBitmapBits(True), "raw", "BGRX", 0, 1)
        win32gui.DeleteObject(bmp.GetHandle())
        mem.DeleteDC()
        dc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hdc)
        img = folder() / "header.png"
        im.crop((0, 0, w, h)).resize((w * 2, h * 2)).save(img)
        r2 = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(OCR_PS1), "-Path", str(img)],
                            capture_output=True, text=True, encoding="utf-8", timeout=30, creationflags=0x08000000)
        img.unlink(missing_ok=True)
        lines = []
        for ln in r2.stdout.splitlines():
            y, _, text = ln.partition("\t")
            if y.isdigit() and 40 <= int(y) <= 140:  # 2배 확대 기준: 제목줄(~22) 아래, 받는 사람 줄(~154) 위
                lines.append(text)
        return " ".join(lines) if lines else None
    except Exception as e:
        log(f"OCR 실패: {e}")
        return None


# ──────────────────────────── 맡기기 ────────────────────────────

def claude_exe() -> str | None:
    found = shutil.which("claude")
    if found:
        return found
    ext = pathlib.Path(os.environ.get("USERPROFILE", str(pathlib.Path.home()))) / ".vscode" / "extensions"

    def version(p: pathlib.Path) -> tuple:
        m = re.search(r"claude-code-(\d+(?:\.\d+)*)", str(p))
        return tuple(int(x) for x in m.group(1).split(".")) if m else ()

    exes = sorted(ext.glob("anthropic.claude-code-*/resources/native-binary/claude.exe"), key=version)
    return str(exes[-1]) if exes else None


def hand_over(watch: dict, body: str, hit: dict) -> str:
    """넘기기. 'session'(기본, 등록한 Claude 대화창이 events.log 를 지켜보다 이어서 함) 이면 지시 파일만 쓰고
    기록에 '맡김(대화창)' 줄을 남긴다. 'terminal' 이면 새 터미널에서 Claude(또는 --cmd)를 켠다.
    새 터미널 Claude 는 맥락이 없고, 터미널을 안 써 본 PC 에선 첫 설정 화면에서 멈춘다(2026-12-22) → 기본 아님."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    runs = folder() / "runs"
    runs.mkdir(exist_ok=True)
    cwd = watch.get("cwd") or str(REPO_DIR)
    if watch.get("hand") == "session" and not watch.get("cmd"):
        prompt = runs / f"{stamp}-w{watch['id']}.md"
        prompt.write_text(build_prompt(watch, body, hit), encoding="utf-8")
        log(f"#{watch['id']} 맡김(대화창) → {prompt}")
        return f"맡김(대화창) → {prompt.name}"
    if watch.get("cmd"):
        line = watch["cmd"]
    else:
        exe = claude_exe()
        if not exe:
            return "claude 실행 파일을 못 찾음"
        prompt = runs / f"{stamp}-w{watch['id']}.md"
        prompt.write_text(build_prompt(watch, body, hit), encoding="utf-8")
        # 지시문은 파일로 — 윈도우 명령줄로 여러 줄·따옴표를 넘기면 깨진다
        line = f"& '{exe}' '{prompt} 파일을 읽고 거기 적힌 일을 해 줘.'"
    ps1 = runs / f"{stamp}-w{watch['id']}.ps1"
    ps1.write_text("[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)\n"
                   f"Set-Location -LiteralPath '{cwd}'\n"
                   f"Write-Host '지비톡 회신 맡기기 #{watch['id']} — {watch.get('to') or ''}'\n{line}\n",
                   encoding="utf-8-sig")
    args = ["powershell", "-NoExit", "-ExecutionPolicy", "Bypass", "-File", str(ps1)]
    wt = shutil.which("wt")
    try:
        if wt:
            subprocess.Popen([wt, "-w", "new", "-d", cwd] + args)
        else:
            subprocess.Popen(args, cwd=cwd, creationflags=0x00000010)  # CREATE_NEW_CONSOLE
    except OSError as e:
        return f"터미널을 못 켬: {e}"
    return f"맡김 → {ps1.name}"


# ──────────────────────────── 감시 (뒤에서 도는 것) ────────────────────────────

class Watcher:
    def __init__(self):
        import tkinter as tk
        self.tk = tk
        self.root = tk.Tk()
        self.root.withdraw()
        self.font = ("맑은 고딕", 11)
        self.events: queue.Queue = queue.Queue()
        self.seen: dict[str, dict] = {}   # 본문 해시 → {'ocr': OCR 해 봤나}
        self.stop = threading.Event()

    def toast(self, text: str, ms: int = 6000):
        t = self.tk.Toplevel(self.root)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        self.tk.Label(t, text=text, font=self.font, bg="#222", fg="white", padx=14, pady=8,
                      wraplength=520, justify="left").pack()
        t.update_idletasks()
        t.geometry(f"+{t.winfo_screenwidth() - t.winfo_width() - 24}+{t.winfo_screenheight() - t.winfo_height() - 80}")
        t.after(ms, t.destroy)

    # 뒤 스레드: 읽고 판단만, 창은 앞 스레드에서
    def scan_loop(self):
        first = True
        while not self.stop.is_set():
            try:
                ws = load_watches()
                if expire(ws):
                    save_watches(ws)
                live = waiting(ws)
                if not live:
                    self.events.put(("quit", None))
                    return
                for win in read_windows():
                    key = hashlib.sha256(win["body"].encode("utf-8")).hexdigest()[:16]
                    st = self.seen.setdefault(key, {"ocr": False, "done_ids": set()})
                    need_ocr = not st["ocr"] and not win["iconic"] and any(w.get("to") for w in live)
                    sender = sender_header(win["hwnd"]) if need_ocr else None
                    if need_ocr:
                        st["ocr"] = True
                    for w in live:
                        if w["id"] in st["done_ids"] or key in w.get("ignored", []):
                            continue
                        hit = judge(w, win["body"], sender)
                        if hit:
                            st["done_ids"].add(w["id"])
                            self.events.put(("hit", (w["id"], win["body"], hit, key)))
                if first:
                    log(f"감시 시작: 기다리는 것 {len(live)}개, 열린 쪽지 창 {len(self.seen)}개")
                    first = False
            except Exception as e:
                log(f"감시 오류: {e!r}")
            self.stop.wait(POLL_SEC)

    def poll(self):
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == "quit":
                    log("기다릴 것이 없어 끔")
                    self.root.after(7000, self.root.destroy)
                    return
                if kind == "hit":
                    self.on_hit(*data)
        except queue.Empty:
            pass
        self.root.after(300, self.poll)

    def on_hit(self, wid: int, body: str, hit: dict, key: str):
        ws = load_watches()
        w = next((x for x in ws if x["id"] == wid and x["status"] == "waiting"), None)
        if not w:
            return
        with open(folder() / "matches.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "id": wid, "how": hit["how"],
                                "done": hit["done"], "body": body}, ensure_ascii=False) + "\n")
        first = (hit["reply"].splitlines() or [""])[0][:60]
        log(f"#{wid} 답 찾음 ({hit['how']}, 했다={hit['done']})")
        if not hit["done"]:
            w.setdefault("ignored", []).append(key)
            save_watches(ws)
            self.toast(f"📨 {w.get('to') or ''} 회신 왔어요 — 아직 '했다'는 말은 없어 계속 기다립니다\n“{first}”")
            return
        self.ask(w, body, hit, key)

    def ask(self, w: dict, body: str, hit: dict, key: str):
        tk = self.tk
        win = tk.Toplevel(self.root)
        win.title(f"지비톡 회신 — {w.get('to') or ''}")
        win.attributes("-topmost", True)
        frm = tk.Frame(win, padx=16, pady=12)
        frm.pack(fill="both", expand=True)
        warn = "\n⚠ 보낸 사람을 확인하지 못했어요. 이 쪽지가 맞는지 봐 주세요." if hit.get("unsure") else ""
        tk.Label(frm, text=f"{w.get('to') or ''} 선생님 회신 ({hit['how']}){warn}", font=(self.font[0], 11, "bold"),
                 justify="left", anchor="w").pack(fill="x")
        txt = tk.Text(frm, width=60, height=8, font=self.font, wrap="word")
        txt.insert("1.0", hit["reply"][:1500])
        txt.configure(state="disabled")
        txt.pack(fill="both", expand=True, pady=6)
        where = "Claude 대화창(등록한 곳)에" if w.get("hand") == "session" else "새 터미널 Claude 에게"
        what = f"명령: {w['cmd']}" if w.get("cmd") else f"{where}: {w.get('task') or '회신 보고 이어서'}"
        tk.Label(frm, text=what, font=self.font, wraplength=520, justify="left", anchor="w", fg="#1a4").pack(fill="x")
        row = tk.Frame(frm)
        row.pack(fill="x", pady=(10, 0))

        def finish(status: str, note: str):
            ws = load_watches()
            for x in ws:
                if x["id"] == w["id"]:
                    x["status"] = status
                    x["answered"] = datetime.now().isoformat(timespec="seconds")
                    x["answer_key"] = key
                    if status == "waiting":
                        x.setdefault("ignored", []).append(key)
            save_watches(ws)
            log(f"#{w['id']} {note}")
            win.destroy()

        def go(*_):
            msg = hand_over(w, body, hit)
            if msg.startswith("맡김(대화창)"):
                finish("handed", msg)
                self.toast("✅ Claude 대화창에서 이어서 합니다.\n대화창이 닫혀 있었으면 '지비톡 회신 이어서'라고 말씀해 주세요.", 9000)
                return
            finish("done" if msg.startswith("맡김") else "replied", msg)
            self.toast(f"✅ {msg}" if msg.startswith("맡김") else f"⚠ {msg} — `reply_watch.py act {w['id']}` 로 다시")

        tk.Button(row, text="맡기기 (Enter)", font=self.font, command=go, bg="#1a4", fg="white").pack(side="left")
        tk.Button(row, text="나중에", font=self.font,
                  command=lambda: finish("replied", "나중에 — act 로 다시 맡길 수 있음")).pack(side="left", padx=8)
        tk.Button(row, text="이 쪽지 아님", font=self.font,
                  command=lambda: finish("waiting", "이 쪽지 아님 — 계속 기다림")).pack(side="left")
        win.bind("<Return>", go)
        win.bind("<Escape>", lambda *_: finish("replied", "나중에(Esc)"))
        win.update_idletasks()
        win.geometry(f"+{win.winfo_screenwidth() - win.winfo_width() - 40}+{max(40, win.winfo_screenheight() // 3)}")
        win.lift()
        win.focus_force()
        # 본문 전체는 'act' 때 다시 쓰도록 남겨 둔다
        (folder() / f"last-{w['id']}.txt").write_text(body, encoding="utf-8")
        (folder() / f"last-{w['id']}.json").write_text(json.dumps(hit, ensure_ascii=False), encoding="utf-8")

    def run(self):
        threading.Thread(target=self.scan_loop, daemon=True).start()
        self.root.after(300, self.poll)
        self.root.mainloop()
        self.stop.set()


# ──────────────────────────── 명령 ────────────────────────────

def _is_running() -> bool:
    h = ctypes.windll.kernel32.OpenMutexW(0x00100000, False, MUTEX_NAME)  # SYNCHRONIZE
    if h:
        ctypes.windll.kernel32.CloseHandle(h)  # 안 닫으면 꺼진 뒤에도 켜진 것으로 보인다(quick_save 교훈)
    return bool(h)


def start_background() -> str:
    if _is_running():
        return "이미 켜져 있음"
    pyw = pathlib.Path(sys.executable).with_name("pythonw.exe")
    exe = str(pyw if pyw.is_file() else sys.executable)
    subprocess.Popen([exe, str(pathlib.Path(__file__).resolve()), "run"], cwd=str(SKILL_DIR),
                     creationflags=0x00000008 | 0x01000000)  # DETACHED_PROCESS | CREATE_BREAKAWAY_FROM_JOB
    return "켰음"


def cmd_add(a) -> int:
    ws = load_watches()
    wid = max([w["id"] for w in ws], default=0) + 1
    w = {"id": wid, "created": datetime.now().isoformat(timespec="minutes"), "status": "waiting",
         "to": a.to or "", "sent": a.sent or "", "keywords": [k for k in (a.keywords or "").split(",") if k.strip()],
         "done": a.done or DEFAULT_DONE, "task": a.task or "", "cmd": a.cmd or "", "cwd": a.cwd or "",
         "expires": (date.today() + timedelta(days=a.days)).isoformat(),
         "hand": a.hand or ("session" if os.environ.get("CLAUDECODE") else "terminal")}
    if not (w["to"] or w["sent"] or w["keywords"]):
        print("누구 답을 기다릴지 --to, --sent, --keywords 중 하나는 주세요.")
        return 2
    # 지금 열려 있는 쪽지는 '이미 본 것'으로 — 예전 쪽지에 '했어요'가 있어도 다시 묻지 않게
    try:
        wins = read_windows()
    except Exception as e:
        wins = []
        print(f"(지비톡 창을 못 읽음: {e} — 지비톡이 켜져 있는지 확인)")
    w["ignored"] = [hashlib.sha256(x["body"].encode("utf-8")).hexdigest()[:16] for x in wins]
    ws.append(w)
    save_watches(ws)
    log(f"#{wid} 등록: to={w['to']} sent={bool(w['sent'])} kw={w['keywords']} ~{w['expires']}")
    print(f"#{wid} 등록 — {w['to'] or w['keywords'] or '보낸 글'} 회신을 {w['expires']}까지 기다립니다. 감시: {start_background()}")
    if w["hand"] == "session":
        print(f"대화창 Claude 는 이 기록을 지켜볼 것(Monitor): {folder() / 'events.log'}  — '답 찾음'·'맡김(대화창)' 줄")
    return 0


def cmd_list(_a) -> int:
    ws = load_watches()
    if expire(ws):
        save_watches(ws)
    if not ws:
        print("기다리는 것이 없어요.")
    for w in ws:
        print(f"#{w['id']} [{w['status']}] {w['to'] or '-'} ~{w['expires']} — {w['task'] or w['cmd'] or '(할 일 없음: 알림만)'}")
        if w["status"] == "handed":
            got = sorted((folder() / "runs").glob(f"*-w{w['id']}.md"))
            print(f"    ↳ 대화창에 넘김, 아직 안 끝냄: {got[-1] if got else '(지시 파일 없음)'}  — 끝나면 close {w['id']}")
    print(f"감시: {'켜짐' if _is_running() else '꺼짐'}")
    return 0


def cmd_cancel(a) -> int:
    ws = load_watches()
    for w in ws:
        if w["id"] == a.id:
            w["status"] = "cancelled"
    save_watches(ws)
    print(f"#{a.id} 취소")
    return 0


def cmd_close(a) -> int:
    ws = load_watches()
    for w in ws:
        if w["id"] == a.id:
            w["status"] = "done"
    save_watches(ws)
    log(f"#{a.id} 끝냄")
    print(f"#{a.id} 끝냄")
    return 0


def cmd_act(a) -> int:
    ws = load_watches()
    w = next((x for x in ws if x["id"] == a.id), None)
    body_p, hit_p = folder() / f"last-{a.id}.txt", folder() / f"last-{a.id}.json"
    if not w or not body_p.is_file():
        print("그 번호로 받은 회신이 없어요.")
        return 1
    msg = hand_over(w, body_p.read_text(encoding="utf-8"), json.loads(hit_p.read_text(encoding="utf-8")))
    if msg.startswith("맡김"):
        w["status"] = "handed" if msg.startswith("맡김(대화창)") else "done"
        save_watches(ws)
    print(msg)
    return 0


def cmd_scan(a) -> int:
    live = waiting(load_watches())
    wins = read_windows()
    print(f"열린 쪽지 창 {len(wins)}개, 기다리는 것 {len(live)}개")
    for win in wins:
        reply, quote = split_reply(win["body"])
        sender = None if a.no_ocr else sender_header(win["hwnd"])
        hits = [(w["id"], judge(w, win["body"], sender)) for w in live]
        print(f"- {win['title']}{' (최소화)' if win['iconic'] else ''} 회신={'예' if quote else '아니오'}"
              f" 보낸사람OCR={'못 읽음' if sender is None else '읽음'} 맞음={[i for i, h in hits if h] or '없음'}")
    return 0


def cmd_stop(_a) -> int:
    p = folder() / "running.pid"
    if not p.is_file():
        print("켜져 있지 않아요.")
        return 0
    r = subprocess.run(["taskkill", "/PID", p.read_text(encoding="utf-8").strip(), "/F"], capture_output=True, text=True)
    p.unlink(missing_ok=True)
    print("껐어요." if r.returncode == 0 else "이미 꺼져 있었어요.")
    return 0


def cmd_run(a) -> int:
    if a.if_watches and not waiting(load_watches()):
        return 0
    h = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return 0
    pid = folder() / "running.pid"
    pid.write_text(str(os.getpid()), encoding="utf-8")
    try:
        Watcher().run()
    except Exception as e:
        log(f"감시가 멈춤: {e!r}")
        raise
    finally:
        pid.unlink(missing_ok=True)
        ctypes.windll.kernel32.CloseHandle(h)
    return 0


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    load_env()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("add", help="회신 기다리기 등록(감시도 켬)")
    s.add_argument("--to", help="답할 사람 이름(지비톡 머리글과 비교)")
    s.add_argument("--sent", help="내가 보낸 쪽지 글 일부(회신의 원본메시지와 비교 — 가장 확실)")
    s.add_argument("--keywords", help="쉼표로: 답에 이 말이 있으면 맞음(보낸 사람을 못 읽을 때)")
    s.add_argument("--done", help=f"'했다' 판단 정규식(기본 {DEFAULT_DONE})")
    s.add_argument("--task", help="답이 오면 Claude 에게 맡길 일")
    s.add_argument("--cmd", help="Claude 대신 실행할 명령(PowerShell 한 줄)")
    s.add_argument("--cwd", help="실행 폴더(기본 저장소)")
    s.add_argument("--hand", choices=["session", "terminal"],
                   help="넘기는 곳: session=등록한 Claude 대화창(Claude 안에서 등록하면 기본), terminal=새 터미널 Claude")
    s.add_argument("--days", type=int, default=DEFAULT_DAYS, help=f"며칠 기다릴지(기본 {DEFAULT_DAYS})")
    s.set_defaults(func=cmd_add)
    sub.add_parser("list").set_defaults(func=cmd_list)
    s = sub.add_parser("cancel")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_cancel)
    s = sub.add_parser("close", help="넘겨받은 일을 끝냄으로 표시")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_close)
    s = sub.add_parser("act", help="'나중에' 했던 회신을 지금 맡기기")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_act)
    s = sub.add_parser("scan", help="열린 쪽지 창을 한 번 읽고 판단만 출력")
    s.add_argument("--no-ocr", action="store_true")
    s.set_defaults(func=cmd_scan)
    s = sub.add_parser("run", help="감시(보통 add 가 뒤에서 켬)")
    s.add_argument("--if-watches", action="store_true", help="기다리는 것이 있을 때만(수업 비서 bat 용)")
    s.set_defaults(func=cmd_run)
    sub.add_parser("stop").set_defaults(func=cmd_stop)
    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
