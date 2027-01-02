"""중앙 .env 가 옛 모양으로 돌아갔는지 살핀다 (docs/knowhow/env-file.md).

    python tools/env_watch.py            # 지금 상태(이름만 — 값은 절대 안 찍음)
    python tools/env_watch.py --accept   # 일부러 지운·바꾼 것이면: 지금 모양을 새 기준으로

저절로: 매니저 되살리기(skills/util-chrome-profiles/keep_alive.py, 5분마다)가 watch() 를 부른다.
- .env 가 바뀔 때마다 사본을 `96. 인증\\_backup\\auto\\` 에 남긴다(최근 20개) — 되살릴 때 쓴다.
- 기준과 견줘 ① 이름이 없어지거나 값이 빈 것 ② 비밀번호·키·계정이 옛 사본의 값으로 돌아간 것을 찾는다.
- 10분 넘게 그대로면(고치는 중·OneDrive 맞추는 중이 아니면) 작은 알림창을 한 번 띄운다. 초점은 안 뺏는다.
기준·알림 기록은 이 PC 의 my-skills-data/_env_watch/state.json (이름만 있음).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "_shared"))
import skill_env  # noqa: E402

KEEP = 20
WAIT = 600   # 이만큼 그대로여야 알림
SECRET = re.compile(r"PW|PASS|KEY|TOKEN|SECRET|(^|_)ID(_|$)", re.I)


def parse(path: Path) -> dict[str, str]:
    """줄 그대로의 이름→값(${…} 는 안 풀어 봄). 같은 이름이 두 번이면 뒤엣것."""
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    return {m[1]: m[2].strip() for m in re.finditer(r"^[ \t]*(?:export )?([A-Za-z_]\w*)[ \t]*=(.*)$", text, re.M)}


def state_file() -> Path:
    return skill_env.data_dir("_env_watch") / "state.json"


def load(path: Path) -> dict:
    end = time.monotonic() + 1
    while True:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"__missing__": True}
        except ValueError:
            if time.monotonic() < end:
                time.sleep(0.005 + (time.monotonic() % 0.02))
                continue
            return {"__broken__": True}
        except OSError:
            if time.monotonic() >= end:
                raise OSError(f"상태 파일을 읽지 못함: {path}")
            time.sleep(0.005 + (time.monotonic() % 0.02))
            continue
        if isinstance(value, dict):
            return value
        return {"__broken__": True}


def preserve_broken(path: Path) -> None:
    """깨진 상태 파일을 새 상태로 바꾸기 직전에 보관한다."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    broken = path.with_name(f"{path.name}.broken-{stamp}")
    try:
        shutil.copy2(path, broken)   # 옮기면 바로 뒤 저장이 실패했을 때 '처음'으로 보인다
    except OSError as exc:
        raise OSError(f"깨진 상태 파일을 보존하지 못함: {path}") from exc


def save_loaded(path: Path, st: dict, previous: dict) -> None:
    if previous.get("__broken__"):
        preserve_broken(path)
    save(path, st)


def save(path: Path, st: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(st, ensure_ascii=False, indent=1))
        end = time.monotonic() + 1
        while True:
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if time.monotonic() >= end:
                    raise
                time.sleep(0.005 + (time.monotonic() % 0.02))
    finally:
        tmp.unlink(missing_ok=True)


def copies(env: Path) -> list[Path]:
    return sorted((env.parent / "_backup" / "auto").glob("env-*.txt"))


def keep_copy(env: Path) -> str:
    """고친 시각을 이름으로 사본 하나 — 여러 PC 가 같은 판을 봐도 이름이 같아 겹치지 않는다."""
    out = env.parent / "_backup" / "auto" / f"env-{time.strftime('%Y%m%d-%H%M%S', time.localtime(env.stat().st_mtime))}.txt"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(env.read_bytes())
        for old in copies(env)[:-KEEP]:
            old.unlink(missing_ok=True)
    return out.name


def compare(now: dict, good: dict, older: list[dict]) -> tuple[list[str], list[str]]:
    """(없어지거나 빈 이름, 옛 값으로 돌아간 이름)."""
    lost = sorted(k for k, v in good.items() if v and not now.get(k))
    back = sorted(k for k, v in now.items() if v and SECRET.search(k) and good.get(k) and good[k] != v
                  and any(o.get(k) == v for o in older))
    return lost, back


def watch(env: Path | None = None, st_path: Path | None = None, now: float | None = None, alert=None) -> dict:
    """한 번 살핀다. 문제가 있으면 {'lost': [...], 'back': [...]}, 없으면 {}."""
    env = env or skill_env.central_env_path()
    if not env:
        return {}
    st_path = st_path or state_file()
    now = time.time() if now is None else now
    try:
        st = load(st_path)
    except OSError:
        return {}
    was_broken = bool(st.get("__broken__"))
    copy = keep_copy(env)
    folder = env.parent / "_backup" / "auto"
    cur = parse(env)
    if st.get("__missing__"):   # 파일이 없을 때만 처음
        save(st_path, {"names": sorted(k for k, v in cur.items() if v), "good": copy})
        return {}
    if not st.get("__broken__") and copy == st.get("good"):
        if st.get("problem"):
            save(st_path, {"names": st["names"], "good": copy})
        return {}
    saved_copies = copies(env)
    if st.get("__broken__"):
        good_file = saved_copies[-2] if len(saved_copies) > 1 else saved_copies[-1] if saved_copies else None
        if good_file is None:
            return {}
        good = parse(good_file)
        st = {"names": sorted(k for k, v in good.items() if v), "good": good_file.name}
    else:
        good_file = folder / st.get("good", "")
        good = parse(good_file) if good_file.is_file() else dict.fromkeys(st.get("names", []), "?")   # 기준 사본이 밀려났으면 이름만
    previous_name = st.get("good", "")
    older = [parse(p) for p in copies(env) if p.name < previous_name] if good_file.is_file() else []
    lost, back = compare(cur, good, older)
    if not lost and not back:
        save_loaded(st_path, {"names": sorted(k for k, v in cur.items() if v), "good": copy}, {"__broken__": was_broken})
        return {}
    problem = {"lost": lost, "back": back}
    if st.get("problem") != problem:
        st.update(problem=problem, since=now, told=False)
    elif not st.get("told") and now - st.get("since", now) >= WAIT:
        (alert or popup)(problem)
        st["told"] = True
    save_loaded(st_path, st, {"__broken__": was_broken})
    return problem


def accept(env: Path | None = None, st_path: Path | None = None) -> None:
    env = env or skill_env.central_env_path()
    path = st_path or state_file()
    try:
        st = load(path)
    except OSError:
        st = {}
    save_loaded(path, {"names": sorted(k for k, v in parse(env).items() if v), "good": keep_copy(env)}, st)


def message(p: dict) -> str:
    def few(names):
        return ", ".join(names[:6]) + (f" 등 {len(names)}개" if len(names) > 6 else "")
    lines = ["비밀값 파일(.env)이 옛 모양으로 돌아간 것 같아요."]
    if p["lost"]:
        lines.append(f"· 없어진 이름: {few(p['lost'])}")
    if p["back"]:
        lines.append(f"· 옛 값으로 돌아간 것: {few(p['back'])}")
    return "\n".join(lines + ["", "Claude 나 반중력에게 “.env 돌아갔어, 되살려 줘”라고 하시면 됩니다."])


def popup(p: dict) -> None:
    """알림창은 따로 띄운다 — 부른 쪽(5분 점검)이 기다리지 않게."""
    exe = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(exe if exe.is_file() else sys.executable), str(Path(__file__).resolve()), "--popup", json.dumps(p)],
                     close_fds=True, creationflags=0x00000008 if sys.platform == "win32" else 0)


def show_popup(p: dict) -> None:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    w = tk.Toplevel(root, bg="#222", padx=16, pady=12)
    w.overrideredirect(True)   # 제목줄이 없는 창은 초점을 안 가져간다
    w.attributes("-topmost", True)
    font = ("맑은 고딕", 11)
    tk.Label(w, text=message(p), font=font, bg="#222", fg="white", justify="left", wraplength=460).pack(anchor="w")
    row = tk.Frame(w, bg="#222")
    row.pack(anchor="e", pady=(10, 0))
    status = tk.Label(w, text="", font=font, bg="#222", fg="white", justify="left")
    status.pack(anchor="w")

    def accept_click() -> None:
        try:
            accept()
        except OSError:
            status.config(text="저장하지 못했어요")
            return
        root.destroy()

    tk.Button(row, text="일부러 바꿨어요", font=font, command=accept_click).pack(side="left", padx=6)
    tk.Button(row, text="닫기", font=font, command=root.destroy).pack(side="left")
    w.update_idletasks()
    w.geometry(f"+{w.winfo_screenwidth() - w.winfo_width() - 24}+{w.winfo_screenheight() - w.winfo_height() - 80}")
    root.mainloop()


def pending() -> str:
    """현황표용 한 줄(알림이 남아 있으면)."""
    try:
        p = load(state_file()).get("problem")
    except OSError:
        return ""
    return f"⚠ 중앙 .env 가 옛 모양으로 돌아간 듯 — 없어짐 {len(p['lost'])}·옛 값 {len(p['back'])} → docs/knowhow/env-file.md" if p else ""


def main() -> int:
    if "--popup" in sys.argv:
        show_popup(json.loads(sys.argv[sys.argv.index("--popup") + 1]))
        return 0
    sys.stdout.reconfigure(encoding="utf-8")
    if "--accept" in sys.argv:
        accept()
        print("지금 모양을 새 기준으로 잡았어요.")
        return 0
    try:
        st = load(state_file())
        p = watch(alert=lambda _: None) if not st.get("problem") else st["problem"]
    except OSError:
        print("상태 파일을 읽지 못했어요. 다음 점검 때 다시 확인합니다.")
        return 0
    env = skill_env.central_env_path()
    print(message(p) if p else "괜찮아요 — 없어지거나 옛 값으로 돌아간 것이 없어요.")
    if env:
        try:
            print(f"기준 {load(state_file()).get('good')} · 사본 {len(copies(env))}개: {env.parent / '_backup' / 'auto'}")
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
