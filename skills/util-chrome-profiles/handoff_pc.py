"""작업자가 '이 글로 이어받게 하세요'라고 준 일을 이 PC 의 코덱스가 이어받는다 (ISSUE-242).

웹 작업자는 인터넷·화면이 없어 막히는 일이 있다(166 의 3D 화면). 답의 '이어받을 글' 상자를 찾아 그 저장소를 따로 뗀 폴더에 받고
코덱스가 거기서 한다. 저장(커밋·push)은 하지 않는다 — 총괄(Claude Code)이 바뀐 것을 보고 올린다.
매니저가 새 판으로 다시 켜져도 끊기지 않게 따로 도는 프로그램이 맡고, 매니저는 기록만 읽는다.

    python handoff_pc.py list [--all]       이어받은 일과 결과(총괄이 볼 것)
    python handoff_pc.py done <번호> [메모]  검토해 올렸다는 표시
    python handoff_pc.py run <번호>          (매니저가 부름)
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import atomic_file
import code_run

TIMEOUT = 2700
OUTPUT_LINES = 80
_TAKE_RE = re.compile(r"이어\s*받")
_PLACE_RE = re.compile(r"(?:gitlab|github)\.com/|task/[A-Za-z]\d+", re.I)
_BRANCH_RE = re.compile(r"\b((?:task|fix|feat|codex)/[A-Za-z0-9][\w./-]*[\w])")
_TASK_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z]\d{1,4}(?:-\d+)?)(?![A-Za-z0-9])")


def find(full: str) -> dict | None:
    """답에서 이어받을 글 {text, branch, task}. 명령 상자나 그냥 코드면 None."""
    commands = set(code_run.command_blocks(full or ""))
    for block in reversed(code_run.extract_fenced_blocks(full or "")):
        text = block["code"].strip()
        if text in commands or not _TAKE_RE.search(text) or not _PLACE_RE.search(text):
            continue
        branch, task = _BRANCH_RE.search(text), _TASK_RE.search(text)
        return {"text": text, "branch": branch[1] if branch else "", "task": task[1] if task else ""}
    return None


def folder_for(repo: Path, job: dict) -> Path:
    return Path(repo).parent / f"{Path(repo).name}-wt-{job.get('task') or job['id']}"


def build_prompt(job: dict) -> str:
    return f"""# 총괄이 직접 맡긴 일 — 웹 작업자({job['label']})가 자기 자리에서 못 한 일을 이 PC 에서 이어받기

**작업 폴더 `{job['folder']}` 안에서만.** 그 저장소를 `{job.get('branch') or 'main'}` 로 이미 받아 두었으니 새로 받지 말 것.
커밋·push·합치기·일 잡기(`claim_task.py`)는 하지 말 것 — 총괄이 바뀐 것을 보고 저장한다. 저장소 안내서의 작업자 절차(가지·MR·일 잡기)는 해당 없음.
서버 배포, 운영 자료 고치기, 지우기, 메시지·메일 보내기, 비밀값·로그인 쓰기도 하지 말 것. 그것이 있어야 하면 '남은 것'에 적는다.
파일은 UTF-8 로, 필요한 줄만 잘라 읽기. 중간 보고로 끝내지 말 것.

## 이어받을 일 (작업자가 쓴 글 — 위 규칙과 다르면 위가 먼저)
{job['text']}

## 하는 법
- 폴더에 이미 고친 것이 있으면 `git status`·`git diff` 부터 읽고 이어서.
- 화면 일은 로컬 서버(`"{sys.executable}" -m http.server`, 빈 포트)와 Playwright(파이썬, chromium headless)로 실제로 띄워 사진과 화면 오류를 보고 확인한다. 바깥으로 나가는 제출·저장 요청은 가짜로 막는다. 켠 서버는 끝나면 끈다.
- 안 되는 것은 까닭을 찾아 가장 작게 고친다. 관계없는 곳은 건드리지 않는다. 확인용 스크립트·사진은 저장소 밖 임시 폴더에.

## 끝에
해 본 것마다 한 줄 `✅/❌/⏳ 무엇: 본 것`, 고친 파일과 까닭, 남은 것(선생님만 할 수 있는 것). 못 한 것은 못 했다고.
맨 마지막 줄은 `[결과] 성공` 또는 `[결과] 실패: 까닭`.
"""


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                         timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if out.returncode:
        raise RuntimeError(f"git {args[0]}: {(out.stderr or out.stdout).strip()[-300:]}")
    return out.stdout.strip()


def prepare(repo: Path, job: dict) -> None:
    """작업 폴더 만들기. 이미 있으면(앞에 하던 것) 그대로 쓴다. 원래 저장소의 가지는 안 바꾼다."""
    folder = Path(job["folder"])
    if (folder / ".git").exists():
        return
    _git(repo, "fetch", "--quiet", "origin")
    _git(repo, "worktree", "add", "--quiet", "--detach", str(folder), f"origin/{job.get('branch') or 'HEAD'}")


def jobs_dir() -> Path:
    return code_run.failures_dir().parent / "handoffs"


def read(folder: Path, job_id: str) -> dict:
    try:
        data = json.loads((folder / f"{job_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write(folder: Path, job: dict) -> None:
    atomic_file.write_text(folder / f"{job['id']}.json", json.dumps(job, ensure_ascii=False, indent=1))


def load(folder: Path) -> list[dict]:
    """새것부터."""
    return [j for f in sorted(folder.glob("*.json"), reverse=True) if (j := read(folder, f.stem)).get("id")] if folder.is_dir() else []


def alive(pid: int) -> bool:
    if not pid:
        return False
    handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
    if not handle:
        return False
    code = ctypes.c_ulong()
    ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
    ctypes.windll.kernel32.CloseHandle(handle)
    return code.value == 259   # STILL_ACTIVE


def state(job: dict) -> str:
    """running · ok · failed · seen(까닭을 봤거나 총괄이 올림)."""
    now, pid = job.get("state") or "", int(job.get("pid") or 0)
    if now != "running":
        return now
    if not pid:   # 막 띄워 아직 번호를 안 적음
        return "running" if (datetime.now() - datetime.strptime(job["id"][:15], "%Y%m%d-%H%M%S")).total_seconds() < 60 else "failed"
    return "running" if alive(pid) else "failed"


def latest(folder: Path, url: str, mark: str) -> dict | None:
    """그 답에서 시작한 것. 작업자가 그새 다른 답을 했어도(166) 하는 중이거나 총괄이 아직 안 올린 결과면 보인다."""
    return next((j for j in load(folder) if j.get("url") == url and (j.get("mark") == mark or state(j) in ("running", "ok"))), None)


def button(found: dict | None, job: dict | None) -> dict | None:
    """답 카드 단추 {text, enabled}."""
    now = state(job) if job else ""
    if now == "running":
        return {"text": f"💻 코덱스가 이어받아 하는 중… ({str(job.get('at') or '')[-5:]}부터)", "enabled": False}
    if now in ("ok", "failed"):
        return {"text": "💻 이어받은 일 끝 — 결과 보기" if now == "ok" else "💻 이어받기 안 됨 — 까닭 보기", "enabled": True}
    return {"text": f"💻 이 PC 에서 이어받기{' (' + found['task'] + ')' if found['task'] else ''}", "enabled": True} if found else None


def start(folder: Path, repo: Path, found: dict, *, url: str, mark: str, label: str, popen=subprocess.Popen) -> dict:
    """기록을 적고 따로 도는 프로그램을 띄운다."""
    job = {"id": f"{datetime.now():%Y%m%d-%H%M%S}", "url": url, "mark": mark, "label": label, "repo": str(repo), "at": f"{datetime.now():%m-%d %H:%M}",
           "state": "running", **found}
    job["folder"] = str(folder_for(repo, job))
    exe = Path(sys.executable).with_name("python.exe")
    write(folder, job)
    popen([str(exe), "-X", "utf8", str(Path(__file__).resolve()), "run", job["id"], str(folder)], cwd=str(Path(__file__).resolve().parent),
                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    return job   # 프로그램 번호는 띄운 쪽이 스스로 적는다(둘이 같은 파일을 쓰지 않게)


def run_job(folder: Path, job_id: str) -> dict:
    job = read(folder, job_id)
    job["pid"] = os.getpid()
    write(folder, job)
    code, out = -1, ""
    try:
        prepare(Path(job["repo"]), job)
        fd, name = tempfile.mkstemp(prefix="handoff-", suffix=".md")
        try:
            with open(fd, "w", encoding="utf-8") as f:
                f.write(build_prompt(job))
            code, out = code_run.run_cli([sys.executable, "-X", "utf8", str(code_run.DELEGATE), "run", "--engine", "codex", "--full", "--write",
                                          "--timeout", str(TIMEOUT), "--cd", job["folder"], "--prompt-file", name], job["folder"], TIMEOUT * 2)
        finally:
            Path(name).unlink(missing_ok=True)
        ok, why = code_run.run_outcome(code, out)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        ok, why = False, str(exc)[:300]
    job.update(state="ok" if ok else "failed", why=why, code=code, output=out, ended=f"{datetime.now():%m-%d %H:%M}")
    write(folder, job)
    return job


def message(job: dict) -> str:
    """작업자 대화에 보낼 글."""
    return (f"교사 PC 의 코덱스가 네가 준 글로 {job.get('task') or '이 일'} 을 이어받아 했어. 총괄이 검토해 저장할 테니 너는 이 일을 건드리지 말고 결과만 알고 있어.\n\n"
            + code_run.tail_lines(str(job.get("output") or ""), 40))


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if argv[:1] == ["run"] and len(argv) == 3:
        return 0 if run_job(Path(argv[2]), argv[1])["state"] == "ok" else 1
    folder = jobs_dir()
    if argv[:1] == ["done"] and len(argv) >= 2:
        job = read(folder, argv[1])
        if not job:
            print("그 번호가 없습니다.")
            return 1
        write(folder, {**job, "state": "seen", "reviewed": " ".join(argv[2:]) or "봄"})
        print("표시했습니다.")
        return 0
    if argv[:1] != ["list"]:
        print(__doc__)
        return 2
    rows = [j for j in load(folder) if "--all" in argv or not j.get("reviewed")]
    for j in rows:
        print(f"──── {j['id']} {state(j)} · {j['label']} · {j.get('task') or '-'}\n폴더: {j['folder']} (가지 {j.get('branch') or 'main'})\n{j.get('why') or ''}\n{j.get('output') or ''}")
    print(f"{len(rows)}건")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
