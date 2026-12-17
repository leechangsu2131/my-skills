"""PC 점검 — 보고만 한다. 지우는 것은 --clean 일 때 %TEMP% 의 7일 넘은 파일뿐."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents
                            if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir, documents_dir  # noqa: E402

DAY = 86400
OLD_DAYS = 90
TEMP_DAYS = 7
BIG = 1024 ** 3
DEPS = {"node_modules", ".venv"}
EXTS = r"\.(?:exe|bat|cmd|vbs|ps1|js|py|pyw|jar|lnk|com)"


# ─────────────── 파일 ───────────────

def is_link(path: str) -> bool:
    """바로가기 링크·윈도우 정션은 따라가지 않는다(밖의 파일을 세거나 지우지 않게)."""
    try:
        st = os.lstat(path)
    except OSError:
        return True
    reparse = getattr(st, "st_file_attributes", 0) & 0x400
    return stat.S_ISLNK(st.st_mode) or bool(reparse)


def walk(top, skip=()):
    for root, dirs, files in os.walk(top):
        dirs[:] = [d for d in dirs if d not in skip and not is_link(os.path.join(root, d))]
        yield root, dirs, files


def tree_size(top) -> int:
    total = 0
    for root, _, files in walk(top):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def newest_mtime(top) -> float:
    """사람이 만지는 파일 중 가장 최근 수정 시각(.git·node_modules·.venv 제외)."""
    newest = 0.0
    for root, _, files in walk(top, skip=DEPS | {".git"}):
        for name in files:
            try:
                newest = max(newest, os.lstat(os.path.join(root, name)).st_mtime)
            except OSError:
                pass
    return newest


def human(n: int) -> str:
    for unit, size in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if n >= size:
            return f"{n / size:.1f} {unit}"
    return f"{n} B"


def day(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d") if ts else "확인 필요"


# ─────────────── 저장소 ───────────────

def git(repo, *args) -> str | None:
    """읽기만 하는 git. 실패하면 None."""
    try:
        r = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(repo), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def find_repos(roots) -> list[Path]:
    found = []
    for base in roots:
        base = Path(base)
        if not base.is_dir():
            continue
        for root, dirs, files in walk(base, skip=DEPS):
            if ".git" in dirs or ".git" in files:
                found.append(Path(root))
                dirs[:] = []
    return sorted(set(found))


def inspect_repo(repo: Path, now: float) -> dict:
    commit = git(repo, "log", "-1", "--format=%ct")
    status = git(repo, "status", "--porcelain")
    remotes = git(repo, "remote")
    ahead = git(repo, "rev-list", "--count", "--branches", "--not", "--remotes")
    if remotes == "":
        unpushed = "원격 없음"
    elif remotes is None or ahead is None:
        unpushed = "확인 필요"
    else:
        unpushed = f"{ahead}개" if int(ahead) else "없음"
    size = tree_size(repo)
    used = max(float(commit or 0), newest_mtime(repo))
    junk = 0
    pack = repo / ".git" / "objects" / "pack"
    if pack.is_dir():
        for f in pack.iterdir():
            if f.name.startswith((".tmp-", "tmp_pack_")) and f.is_file():
                junk += f.stat().st_size
    return {
        "path": str(repo), "size": size, "commit": float(commit or 0), "used": used,
        "changed": None if status is None else len(status.splitlines()),
        "unpushed": unpushed, "junk": junk,
        "stale_big": size > BIG and bool(used) and now - used > OLD_DAYS * DAY,
    }


def old_deps(roots, now: float) -> list[dict]:
    out, seen = [], set()
    for base in roots:
        if not Path(base).is_dir():
            continue
        for root, dirs, _ in walk(base, skip={".git"}):
            hits = [d for d in dirs if d in DEPS]
            dirs[:] = [d for d in dirs if d not in DEPS]
            for name in hits:
                path = os.path.join(root, name)
                if path in seen:
                    continue
                seen.add(path)
                used = max(newest_mtime(root), os.lstat(path).st_mtime)
                if now - used > OLD_DAYS * DAY:
                    out.append({"path": path, "used": used, "size": tree_size(path)})
    return sorted(out, key=lambda d: -d["size"])


# ─────────────── 시작 프로그램 ───────────────

def approved_enabled(value) -> bool | None:
    """StartupApproved 값의 첫 바이트: 짝수=켜짐, 홀수=꺼짐 (공식 문서가 없는 형식)."""
    if not isinstance(value, (bytes, bytearray)) or not value:
        return None
    return value[0] % 2 == 0


def resolve_lnk(path: str) -> str | None:
    cmd = "(New-Object -ComObject WScript.Shell).CreateShortcut($env:PCC_LNK).TargetPath"
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True,
                           text=True, timeout=30, env={**os.environ, "PCC_LNK": path})
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() or None


def read_startup_windows() -> list[dict] | None:
    """[{source, name, command, enabled}]. 윈도우가 아니면 None."""
    if sys.platform != "win32":
        return None
    import winreg

    def values(hive, key):
        try:
            with winreg.OpenKey(hive, key) as k:
                return {n: v for n, v, _ in
                        (winreg.EnumValue(k, i) for i in range(winreg.QueryInfoKey(k)[1]))}
        except OSError:
            return {}

    ver = r"Software\Microsoft\Windows\CurrentVersion"
    approved = ver + r"\Explorer\StartupApproved" + "\\"
    items = []
    hkcu, hklm = winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE
    for source, hive, key, flag in (
        ("HKCU Run", hkcu, ver + r"\Run", "Run"),
        ("HKLM Run", hklm, ver + r"\Run", "Run"),
        ("HKLM Run(32)", hklm, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", "Run32"),
    ):
        state = values(hive, approved + flag)
        for name, command in values(hive, key).items():
            enabled = approved_enabled(state[name]) if name in state else True
            items.append({"source": source, "name": name, "command": str(command), "enabled": enabled})
    for source, hive, env in (("시작 폴더(나)", hkcu, "APPDATA"), ("시작 폴더(전체)", hklm, "PROGRAMDATA")):
        folder = Path(os.environ.get(env, "")) / r"Microsoft\Windows\Start Menu\Programs\Startup"
        if not os.environ.get(env) or not folder.is_dir():
            continue
        state = values(hive, approved + "StartupFolder")
        for f in folder.iterdir():
            if f.name.lower() == "desktop.ini":
                continue
            target = resolve_lnk(str(f)) if f.suffix.lower() == ".lnk" else str(f)
            enabled = approved_enabled(state[f.name]) if f.name in state else True
            items.append({"source": source, "name": f.name, "enabled": enabled,
                          "command": f'"{target}"' if target else ""})
    return items


def target_of(command: str) -> str | None:
    """명령 줄에서 실행 파일만 뽑는다. 뒤의 인자는 토큰이 섞일 수 있어 버린다."""
    text = re.sub(r"%([^%]+)%", lambda m: os.environ.get(m.group(1), m.group(0)), command).strip()
    if text.startswith('"'):
        return text[1:].split('"')[0] or None
    for m in re.finditer(EXTS + r"(?=\s|,|$)", text, re.I):
        return text[:m.end()]
    return text.split()[0] if text else None


def target_state(target: str | None) -> str:
    if not target or "%" in target:
        return "확인 필요"
    if os.path.isabs(target) or re.match(r"[A-Za-z]:[\\/]", target):
        return "있음" if os.path.exists(target) else "없음"
    return "있음" if shutil.which(target) else "확인 필요"


def check_startup(items: list[dict], previous: list[str] | None) -> list[dict]:
    rows = []
    for item in items:
        target = target_of(item["command"])
        key = f'{item["source"]}|{item["name"]}'
        rows.append({**item, "key": key, "target": target, "file": target_state(target),
                     "new": previous is not None and key not in previous})
    return rows


# ─────────────── 드라이브·임시 파일 ───────────────

def drives() -> list[tuple[str, int, int]]:
    names = ([f"{c}:\\" for c in "CDEFGHIJKLMNOPQRSTUVWXYZ"] if sys.platform == "win32" else ["/"])
    out = []
    for name in names:
        try:
            u = shutil.disk_usage(name)
        except OSError:
            continue
        out.append((name, u.free, u.total))
    return out


def old_temp_files(temp, now: float) -> list[tuple[str, int]]:
    out = []
    if not temp or not Path(temp).is_dir():
        return out
    top = Path(temp).resolve()
    if top == top.parent or top == Path.home().resolve():
        return out  # TEMP 가 드라이브 맨 위·사용자 폴더로 잘못 잡힌 경우
    for root, _, files in walk(top):
        for name in files:
            path = os.path.join(root, name)
            try:
                st = os.lstat(path)
            except OSError:
                continue
            changed = st.st_mtime
            if sys.platform == "win32":  # 압축을 푼 새 파일은 수정일이 옛날일 수 있어 만든 날도 봄
                changed = max(changed, st.st_ctime)
            if not is_link(path) and now - changed > TEMP_DAYS * DAY:
                out.append((path, st.st_size))
    return out


def remove_files(files) -> tuple[int, int, int]:
    done = size = failed = 0
    for path, n in files:
        try:
            os.remove(path)
            done, size = done + 1, size + n
        except OSError:
            failed += 1
    return done, size, failed


# ─────────────── 보고서 ───────────────

def cell(value) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def table(head: list[str], rows: list[list]) -> list[str]:
    if not rows:
        return ["없음", ""]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return lines + ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows] + [""]


def build_report(today, roots, repos, startup, disks, deps, temp_line) -> str:
    out = [f"# PC 점검 보고서 {today}", "", "저장소·시작 프로그램은 바꾸지 않았습니다.", "", "## 저장소", "",
           "살펴본 폴더: " + ", ".join(f"`{r}`" + ("" if Path(r).is_dir() else "(없음)") for r in roots), ""]
    out += table(["표시", "폴더", "크기", "마지막 커밋", "마지막 사용", "고친 파일", "안 올린 커밋"], [
        ["⚠ 오래되고 큼" if r["stale_big"] else "", r["path"], human(r["size"]), day(r["commit"]),
         day(r["used"]), "확인 필요" if r["changed"] is None else r["changed"], r["unpushed"]]
        for r in sorted(repos, key=lambda r: -r["size"])])
    out += ["## git 임시 조각", ""]
    out += table(["저장소", "크기"], [[r["path"], human(r["junk"])] for r in repos if r["junk"]])
    out += ["## 시작 프로그램", ""]
    if startup is None:
        out += ["읽지 못함(윈도우에서만 읽습니다).", ""]
    else:
        out += table(["표시", "위치", "이름", "켜짐", "실행 파일", "파일"], [
            [" ".join(t for t, on in (("⚠ 파일 없음", s["file"] == "없음"), ("🆕", s["new"])) if on),
             s["source"], s["name"], {True: "켜짐", False: "꺼짐", None: "확인 필요"}[s["enabled"]],
             s["target"] or "확인 필요", s["file"]] for s in startup])
    out += ["## 드라이브 남은 공간", ""]
    out += table(["드라이브", "남음", "전체"], [[n, human(f), human(t)] for n, f, t in disks])
    out += [f"## {OLD_DAYS}일 넘게 안 쓴 node_modules·.venv", ""]
    out += table(["폴더", "크기", "마지막 사용"], [[d["path"], human(d["size"]), day(d["used"])] for d in deps])
    out += ["## 임시 파일", "", temp_line, ""]
    return "\n".join(out)


def default_roots() -> list[Path]:
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    roots = [home / ".gemini" / "antigravity" / "scratch" / "repos", home / "Documents" / "GitHub"]
    moved = documents_dir() / "GitHub"  # 내 문서가 OneDrive 로 옮겨진 PC
    return roots + ([moved] if moved not in roots and moved.is_dir() else [])


def main(argv=None, *, out_dir=None, temp_dir=None, reader=read_startup_windows, now=None) -> Path:
    ap = argparse.ArgumentParser(description="PC 점검 보고서")
    ap.add_argument("roots", nargs="*", help="살펴볼 폴더(안 주면 기본 폴더)")
    ap.add_argument("--clean", action="store_true", help="%%TEMP%% 의 7일 넘은 파일 지우기")
    args = ap.parse_args(argv)
    now = now or time.time()
    out = Path(out_dir) if out_dir else data_dir("util-pc-checkup")
    (out / "reports").mkdir(parents=True, exist_ok=True)
    roots = [Path(r) for r in args.roots] or default_roots()

    state_file = out / "startup_items.json"
    try:
        previous = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = None
    items = reader()
    startup = None if items is None else check_startup(items, previous)

    old = old_temp_files(temp_dir or os.environ.get("TEMP"), now)
    if args.clean:
        done, size, failed = remove_files(old)
        temp_line = f"{TEMP_DAYS}일 넘은 파일 {done}개({human(size)}) 지움, {failed}개는 못 지움."
    else:
        temp_line = (f"{TEMP_DAYS}일 넘은 파일 {len(old)}개({human(sum(n for _, n in old))}). "
                     "미리보기라 지우지 않음(`--clean` 을 주면 지움).")

    today = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    report = out / "reports" / f"pc_checkup_{today}.md"
    report.write_text(build_report(today, roots, [inspect_repo(r, now) for r in find_repos(roots)],
                                   startup, drives(), old_deps(roots, now), temp_line), encoding="utf-8")
    if startup is not None:
        state_file.write_text(json.dumps([s["key"] for s in startup], ensure_ascii=False), encoding="utf-8")
    print(temp_line)
    print(f"보고서: {report}")
    return report


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    main()
