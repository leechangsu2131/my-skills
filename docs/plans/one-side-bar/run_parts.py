"""지시서 조각을 코덱스(또는 --engine agy 안티그래비티)에 차례로 맡기고, 조각마다 '끝 조건' 시험을 통과해야 다음으로 간다.

python docs/plans/one-side-bar/run_parts.py ga2-parts <작업 폴더(git worktree)> [--from 2] [--to 3] [--engine agy] [--accounts a,b]
조각을 통과하면 작업 폴더 가지에 wip 커밋만 한다. 검토·전체 시험·합치기는 사람(총괄)이 한다.
"""
import argparse
import os
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
DELEGATE = HERE.parents[2] / "skills/util-ai-delegate/delegate.py"
ENV = {**os.environ, "PYTHONUTF8": "1", "QT_QPA_PLATFORM": "offscreen"}


def run(cmd, cwd=None, timeout=None):
    return subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def check(tree, part):
    """끝 조건을 못 넘은 까닭. 넘었으면 빈 글."""
    end = part.split("## 끝 조건")[1]
    files = re.search(r"pytest -q ([^`]+)`", end)[1].split()
    names = re.findall(r"`(test_\w+)`", end)
    skill = tree / "skills/util-chrome-profiles"
    src = "".join(f.read_text(encoding="utf-8", errors="replace") for f in skill.glob("test_*.py"))
    missing = [n for n in names if f"def {n}" not in src]
    run(["git", "add", "-AN", "--", "docs", "skills", "tools"], tree)
    broken = [x for x in run(["git", "diff", "HEAD"], tree).stdout.splitlines() if x.startswith("+") and ("?" * 3 in x or "\ufeff" in x)]
    try:
        r = run([sys.executable, "-m", "pytest", "-q", *files], skill, 400)
    except subprocess.TimeoutExpired:
        return "시험이 400초 안에 안 끝남"
    if missing or broken or r.returncode:
        return f"빠진 시험 {missing} · 깨진 글 {len(broken)}줄 · pytest {r.returncode}\n{r.stdout[-2500:]}"
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parts")
    ap.add_argument("tree", type=pathlib.Path)
    ap.add_argument("--from", dest="start", type=int, default=1)
    ap.add_argument("--to", dest="end", type=int, default=0, help="이 조각까지만(0 = 끝까지)")
    ap.add_argument("--engine", choices=["codex", "agy"], default="codex")
    ap.add_argument("--accounts", default="")
    ap.add_argument("--over-daily", action="store_true", help="안티그래비티 하루 몫을 넘김 — 선생님이 그날 허락한 때만")
    a = ap.parse_args()
    folder, tree = HERE / a.parts, a.tree.resolve()
    if not (tree / ".git").is_file():   # worktree 는 .git 이 파일, 원래 폴더는 폴더
        sys.exit("원래 폴더가 아니라 따로 만든 git worktree 를 주세요.")
    accounts = [x for x in a.accounts.split(",") if x]
    if run([sys.executable, "-c", "import pytest, PySide6"]).returncode:   # .venv 로 켜면 다 해도 끝 조건을 못 넘어 헛되이 다시 맡김(12-23)
        sys.exit(f"{sys.executable} 에 pytest·PySide6 가 없습니다. 둘 다 있는 파이썬으로 실행하세요.")
    for n in range(a.start, (a.end or len(list(folder.glob("p?.md")))) + 1):
        part, why = (folder / f"p{n}.md").read_text(encoding="utf-8"), ""
        for t in range(4):
            text = (folder / "head.md").read_text(encoding="utf-8") + part
            if why:
                text += f"\n## 앞 번에 끝 조건을 못 넘은 까닭 (여기부터)\n```\n{why}\n```\n"
            now = tree.parent / f"{tree.name}-now.md"
            now.write_text(text, encoding="utf-8")
            pick = ["--account", accounts[t % len(accounts)]] if accounts else []
            r = run([sys.executable, str(DELEGATE), "run", "--engine", a.engine, *pick, "--full", "--write",
                     "--timeout", "1500", *(["--over-daily"] if a.over_daily else []), "--cd", str(tree), "--prompt-file", str(now)])
            now.unlink()
            refused = [x for x in r.stderr.splitlines() if "몫" in x and "--over-daily" in x and "선생님께" in x]
            if refused:   # 시작도 못 한 것 — 다시 해도 같으니 멈춘다. 이번 주에 이미 연 계정은 몫에 안 센다
                sys.exit(f"조각 {n}: 맡기지 못함\n" + "\n".join(refused))
            why = check(tree, part)
            print(f"[조각 {n} · {t + 1}번째] {'통과' if not why else '못 넘음: ' + why[:700]}\n{r.stdout[-600:]}\n{r.stderr[-300:]}", flush=True)
            if not why:
                break
        if why:
            sys.exit(f"조각 {n} 에서 멈춤")
        run(["git", "add", "-A", "--", "docs", "skills", "tools"], tree)   # 작업자가 만든 윈도우 캐시(Microsoft/)는 빼고
        run(["git", "commit", "-q", "-m", f"wip: {a.parts} 조각 {n}"], tree)
    print("모두 통과")


if __name__ == "__main__":
    main()
