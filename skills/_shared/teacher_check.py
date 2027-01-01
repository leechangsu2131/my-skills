"""🤖 대신 확인 — '선생님 확인' 가운데 이 PC 에서 저절로 눌러 볼 수 있는 것을 돌리고 결과를 적어 둔다.

시험은 `skills/<스킬>/checks/<이름>.py`. 약속:
  - 진짜 자료·로그인·선생님 화면을 건드리지 않는다(임시 폴더, 안 보이는 크롬). 2분 안에 끝낸다.
  - 한 가지마다 `✔ …`/`✘ …` 한 줄, 맨 끝 줄에 `통과 N / M`. 모두 통과면 끝값 0.
  - 파일 앞쪽 `# 찾는 말: F-1~F-5, …` = 답의 '선생님 확인'에 이 말이 있으면 이 시험. `[자동:<이름>]` 은 늘 통한다.
답 글은 여기 있는 시험을 고르기만 한다 — 글에 적힌 명령을 실행하지 않는다.

    python skills/_shared/teacher_check.py list
    python skills/_shared/teacher_check.py run <이름>
결과: 내 문서\\my-skills-data\\teacher-checks\\results.json (PC 마다)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
try:
    import msvcrt
except ImportError:
    msvcrt = None
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TIMEOUT = 150
RECHECK = 1800          # 같은 시험의 코드가 바뀌었는지 다시 보는 간격(초)
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_COUNT_RE = re.compile(r"^통과 (\d+) / (\d+)", re.M)
_WORDS_RE = re.compile(r"^# 찾는 말:\s*(.+)$", re.M)


def find_checks(root: Path = ROOT) -> dict[str, dict]:
    """{이름: {path, skill, words}}"""
    out = {}
    for path in sorted(root.glob("skills/*/checks/*.py")):
        m = _WORDS_RE.search(path.read_text(encoding="utf-8")[:2000])
        words = [w.strip() for w in m.group(1).split(",") if w.strip()] if m else []
        out[path.stem] = {"path": path, "skill": path.parents[1].name, "words": words + [f"[자동:{path.stem}]"]}
    return out


def match(text: str, checks: dict[str, dict]) -> str:
    flat = re.sub(r"\s+", "", text or "")
    return next((name for name, c in checks.items() if any(re.sub(r"\s+", "", w) in flat for w in c["words"])), "")


def results_path() -> Path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from skill_env import data_dir
    return data_dir("teacher-checks") / "results.json"


def _load_results(path: Path, strict: bool = False) -> dict:
    end = time.monotonic() + 3
    while True:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except ValueError:
            if time.monotonic() < end:
                time.sleep(0.005 + (time.monotonic() % 0.02))
                continue
            try:
                os.replace(path, path.with_name(f"{path.name}.broken-{time.strftime('%Y%m%d-%H%M%S')}"))
            except OSError as exc:
                if strict:
                    raise OSError("깨진 교사 확인 결과를 보존하지 못했어요.") from exc
                return {}
            return {}
        except OSError as exc:
            if time.monotonic() >= end:
                if strict:
                    raise OSError("교사 확인 결과를 읽지 못했어요.") from exc
                return {}
            time.sleep(0.005 + (time.monotonic() % 0.02))
            continue
        if isinstance(data, dict):
            return data
        try:
            os.replace(path, path.with_name(f"{path.name}.broken-{time.strftime('%Y%m%d-%H%M%S')}"))
        except OSError as exc:
            if strict:
                raise OSError("깨진 교사 확인 결과를 보존하지 못했어요.") from exc
            return {}
        return {}


def load_results(path: Path) -> dict:
    return _load_results(path)


def code_rev(skill: str, root: Path = ROOT) -> str:
    """그 스킬을 마지막으로 바꾼 커밋 — 이게 바뀌면 다시 시험한다. 못 읽으면 ''(모름): 같은 판으로 안 치고 시험은 돌린다(ISSUE-249)."""
    try:
        res = subprocess.run(["git", "log", "-1", "--format=%h", "--", f"skills/{skill}"], cwd=root, capture_output=True,
                             text=True, encoding="utf-8", timeout=60, creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):   # git 이 느리거나 없음 — 12-25 12:40 20초 시간 초과로 시험을 못 돌렸음
        return ""
    return res.stdout.strip() if res.returncode == 0 else ""


def run_check(name: str, check: dict, root: Path = ROOT) -> dict:
    """돌려서 {state: passed|failed|error, passed, total, failed, at, rev}. error = 시험 자체를 못 돌림(통과로 안 침)."""
    out = {"state": "error", "passed": 0, "total": 0, "failed": [], "at": datetime.now().strftime("%m-%d %H:%M"),
           "rev": code_rev(check["skill"], root)}
    python = Path(sys.executable).with_name("python.exe") if sys.executable.lower().endswith("pythonw.exe") else sys.executable
    try:
        res = subprocess.run([str(python), str(check["path"])], cwd=root, capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=TIMEOUT, creationflags=_NO_WINDOW,
                             env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    except (OSError, subprocess.TimeoutExpired) as exc:
        out["failed"] = [type(exc).__name__]
        return out
    counts = _COUNT_RE.findall(res.stdout)
    if not counts:
        out["failed"] = (res.stderr.strip().splitlines() or ["결과 줄 없음"])[-1:]
        return out
    out["passed"], out["total"] = map(int, counts[-1])
    out["failed"] = [line[1:].strip()[:120] for line in res.stdout.splitlines() if line.startswith("✘")]
    good = res.returncode == 0 and 0 < out["total"] == out["passed"] and not out["failed"]
    out["state"] = "passed" if good else "failed"
    return out


def save_result(name: str, result: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix(path.suffix + ".lock")
    with lock_path.open("a+b") as lock:
        end = time.monotonic() + 3
        while True:
            try:
                lock.seek(0, os.SEEK_END)
                if lock.tell() == 0:
                    lock.write(b"0"); lock.flush()
                lock.seek(0)
                if msvcrt:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if time.monotonic() >= end:
                    raise OSError("교사 확인 결과 잠금 실패") from exc
                time.sleep(0.01 + (time.monotonic() % 0.02))
        try:
            data = _load_results(path, strict=True)
            data[name] = result
            fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
            tmp = Path(temp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                    f.write(json.dumps(data, ensure_ascii=False, indent=1))
                end = time.monotonic() + 3
                while True:
                    try:
                        os.replace(tmp, path); break
                    except PermissionError as exc:
                        if time.monotonic() >= end:
                            raise OSError("교사 확인 결과 저장 실패") from exc
                        time.sleep(0.01 + (time.monotonic() % 0.02))
            finally:
                tmp.unlink(missing_ok=True)
        finally:
            lock.seek(0)
            if msvcrt:
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def note(result: dict | None) -> str:
    """카드·세로줄에 보일 한 줄."""
    if not result:
        return "🤖 대신 확인하는 중…"
    if result["state"] == "passed":
        return f"🤖 대신 확인함 {result['passed']}/{result['total']} ({result['at']})"
    first = f" — {result['failed'][0]}" if result.get("failed") else ""
    if result["state"] == "failed":
        return f"🤖 대신 확인했는데 {result['total'] - result['passed']}가지 안 됨{first}"
    return f"🤖 대신 확인 못 돌림{first}"


def left_for_teacher(todo: str) -> str:
    """시험이 통과한 뒤에도 선생님께 남는 것: 🙋·👀 뒤의 글, 또는 물음(?)이 있으면 글 전체. 없으면 ''."""
    marks = [i for i in (todo.find("🙋"), todo.find("👀")) if i >= 0]
    if marks:
        return todo[min(marks):].strip()
    return todo if "?" in todo or "？" in todo else ""


class Runner:
    """화면을 안 막는 뒤 스레드 하나로 차례대로 돌린다. 화면은 look() 으로 지금 아는 것만 읽는다."""

    def __init__(self, root: Path = ROOT, path: Path | None = None, on_done=None):
        self.root, self.path = root, path or results_path()
        self.checks = find_checks(root)
        self.on_done = on_done or (lambda name, result: None)
        self.known: dict[str, dict] = {}
        self._asked: dict[str, float] = {}
        self._gate = threading.Lock()

    def look(self, todo: str) -> tuple[str, dict | None]:
        """(시험 이름, 결과). 맞는 시험이 없으면 ('', None), 아직이면 (이름, None) 이고 뒤에서 돌리기 시작한다."""
        name = match(todo, self.checks) if todo else ""
        if name and time.monotonic() - self._asked.get(name, -RECHECK) >= RECHECK:
            self._asked[name] = time.monotonic()
            threading.Thread(target=self._ensure, args=(name,), daemon=True).start()
        return name, self.known.get(name)

    def _ensure(self, name: str) -> None:
        with self._gate:
            check = self.checks[name]
            try:
                old = load_results(self.path).get(name)
                if old and old.get("state") == "passed" and old.get("rev") and old["rev"] == code_rev(check["skill"], self.root):
                    self.known[name] = old
                    return
                self.known.pop(name, None)
                result = run_check(name, check, self.root)
            except Exception as exc:
                result = {"state": "error", "passed": 0, "total": 0, "failed": [f"{type(exc).__name__}: {exc}"[:120]], "at": "", "rev": ""}
            if result["state"] != "error":
                try:
                    save_result(name, result, self.path)
                except OSError:
                    pass   # 시험 결과는 화면에 남기고, 기록 파일 실패는 별도로 알린다.
            self.known[name] = result
        self.on_done(name, result)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    checks, path = find_checks(), results_path()
    if argv[:1] == ["run"] and len(argv) == 2 and argv[1] in checks:
        result = run_check(argv[1], checks[argv[1]])
        try:
            save_result(argv[1], result, path)
        except OSError as exc:
            print(f"⚠ 시험 결과를 저장하지 못했어요: {exc}", file=sys.stderr)
        print(note(result), *result["failed"], sep="\n  ")
        return 0 if result["state"] == "passed" else 1
    old = load_results(path)
    for name, c in checks.items():
        print(f"{name}  ({c['skill']})  찾는 말: {', '.join(c['words'])}\n    {note(old[name]) if name in old else '아직 안 돌림'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
