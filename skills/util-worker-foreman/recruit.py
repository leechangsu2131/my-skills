"""미분류 계정 데려오기(ISSUE-059) — 미분류 크롬 프로필 하나를 골라 그룹으로 옮기고 첫 설정까지.

    python foreman.py recruit <그룹> [<번호>] [--dry-run] [--now] [--profile <매니저 키>] [--steps login,settings,project,connect,group]

- 실제 화면 조작(claude.ai 로그인 → 그룹 프로젝트·지침 → 매니저 그룹 이동 → 커넥터 화면)은
  skills/util-chrome-profiles/new_profile.py setup 을 부른다.
- 선생님이 PC 를 쓰는 중 입력이 엉뚱한 창에 들어가지 않게, --now 가 없으면 무입력 2분을 기다린다.
- google.env 에서는 별칭(ALIAS)만 읽는다 — 이메일·비밀번호는 절대 읽거나 출력·기록하지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import foreman as fm

CHROME_DIR = Path(__file__).resolve().parents[1] / "util-chrome-profiles"
DEFAULT_STEPS = ("login", "settings", "project", "connect", "push", "group")   # new_profile.SETUP_STEPS 와 같게
_ALIAS_KEY = re.compile(r"GOOGLE_WALLPAPER_ACCOUNT_(\d+)_ALIAS")
_ALIAS_NUM = re.compile(r"(?:학생)?(\d+)")
_DIGITS = re.compile(r"\d+")
_STEP_LINE = re.compile(r"^\[[^\]]+\]\s+([a-z_]+):\s+(\S+)(?:\s+(.*))?$")
_FAIL_LINE = re.compile(r"^\[[^\]]+\]\s+(?:멈춤|오류)\(([^)]+)\):\s*(.*)$")
_EMAIL_SCRUB = re.compile(r"[^\s@()<>]+@[^\s@()<>]+\.[^\s@()<>]+")

USAGE = "사용법: python foreman.py recruit <그룹> [<번호>] [--dry-run] [--now] [--profile <매니저 키>] [--steps login,settings,project,connect,group]"


def _new_profile():
    """skills/util-chrome-profiles/new_profile.py 를 지연 import 한다."""
    p = str(CHROME_DIR)
    if p not in sys.path:
        sys.path.insert(0, p)
    import new_profile
    return new_profile


def _scrub(text: str) -> str:
    """출력·기록에 이메일 모양 문자열이 남지 않게 가린다."""
    return _EMAIL_SCRUB.sub("<계정>", str(text or ""))


def school_numbers(env_path: Path | None) -> set[str]:
    """google.env 별칭(GOOGLE_WALLPAPER_ACCOUNT_<i>_ALIAS)에서 숫자 번호 집합('학생180'·'180' → '180')."""
    if not env_path or not env_path.is_file():
        return set()
    try:
        lines = env_path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return set()
    nums: set[str] = set()
    for line in lines:
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        if not _ALIAS_KEY.fullmatch(key.strip()):
            continue
        alias = value.strip().strip('"').strip("'")
        m = _ALIAS_NUM.fullmatch(alias)
        if m:
            nums.add(m.group(1))
    return nums


def unsorted_candidates(state: dict, numbers: set[str], cfg: dict) -> list[dict]:
    """'미분류' 그룹 카드 중 데려올 수 있는 학교 계정 후보를 정렬해 돌려준다.

    제외: 이름 숫자 아님 · numbers 에 없음 · memo_accounts 에 key 있음 · viewing · 일하는 중(is_busy).
    정렬: chat_history 기록 없는 새 계정 먼저 → 창 닫힌 것 먼저 → 번호 작은 순.
    """
    memos = cfg.get("memo_accounts") or {}
    history = cfg.get("chat_history") or {}
    out: list[dict] = []
    for g in state.get("groups") or []:
        if g.get("name") != "미분류":
            continue
        for c in g.get("cards") or []:
            name = str(c.get("name") or "").strip()
            key = str(c.get("key") or "")
            if not _DIGITS.fullmatch(name) or name not in numbers:
                continue
            if key in memos:
                continue
            if c.get("viewing") or fm.is_busy(c):
                continue
            sid = str(c.get("sid") or "")
            fresh = not bool(history.get(sid))
            is_open = bool(c.get("open"))
            why = f"{'새 계정' if fresh else '기록 있음'}·{'창 열림' if is_open else '창 닫힘'}"
            out.append({
                "number": name,
                "key": key,
                "fresh": fresh,
                "open": is_open,
                "why": why,
            })
    out.sort(key=lambda item: (not item["fresh"], item["open"], int(item["number"])))
    return out


def user_idle_seconds() -> float:
    """마지막 키보드·마우스 입력 뒤 지난 초(Windows GetLastInputInfo + GetTickCount64, 아니면 큰 값)."""
    if os.name != "nt":
        return 999999.0
    import ctypes

    class _LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    lii = _LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    tick64 = ctypes.windll.kernel32.GetTickCount64()
    elapsed_ms = (tick64 - lii.dwTime) & 0xFFFFFFFF
    return elapsed_ms / 1000.0


def wait_user_idle(min_idle: float = 120, max_wait: float = 1800,
                   sleep=time.sleep, idle=user_idle_seconds) -> bool:
    """무입력이 min_idle 초가 될 때까지 15초마다 확인한다. 시간(max_wait)을 넘으면 False."""
    poll = 15.0
    waited = 0.0
    printed = False
    while True:
        if idle() >= min_idle:
            return True
        if waited >= max_wait:
            return False
        if not printed:
            wait_label = f"{int(round(min_idle / 60))}분" if min_idle >= 60 else f"{int(min_idle)}초"
            print(f"선생님이 PC 를 쓰는 중 — {wait_label} 쉬면 시작", flush=True)
            printed = True
        step = min(poll, max_wait - waited)
        sleep(step)
        waited += step


def parse_setup_output(text: str) -> dict[str, tuple[str, str]]:
    """setup 출력 줄을 단계 → (표시, 설명) 사전으로 바꾼다. 멈춤·오류는 ('✗', 까닭), 까닭이 👀 로 시작하면 ('👀', 까닭)."""
    out: dict[str, tuple[str, str]] = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        mf = _FAIL_LINE.match(line)
        if mf:
            step = mf.group(1).strip()
            reason = _scrub(mf.group(2).strip())
            if reason.startswith("👀"):   # 약관·나이 확인처럼 선생님 손으로 멈춘 것은 실패가 아님(chrome-profiles ISSUE-155)
                out[step] = ("👀", reason.lstrip("👀 ").strip())
            else:
                out[step] = ("✗", reason)
            continue
        ms = _STEP_LINE.match(line)
        if ms:
            step = ms.group(1).strip()
            mark = _scrub(ms.group(2).strip())
            desc = _scrub((ms.group(3) or "").strip())
            out[step] = (mark, desc)
    return out


def recruit_log_path() -> Path:
    return fm.data_dir(fm.SKILL) / "recruits.jsonl"


def read_recruits(since: datetime | None) -> list[dict]:
    """recruits.jsonl 에서 since 이후(None 이면 전체) 기록을 읽어 돌려준다."""
    path = recruit_log_path()
    if not path.is_file():
        return []
    out: list[dict] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict):
            continue
        if since is not None:
            raw_ts = str(entry.get("time") or "")
            try:
                ts = datetime.fromisoformat(raw_ts)
            except ValueError:
                continue
            cmp_ts = ts.replace(tzinfo=None) if ts.tzinfo and not since.tzinfo else ts
            cmp_since = since.replace(tzinfo=None) if since.tzinfo and not ts.tzinfo else since
            if cmp_ts < cmp_since:
                continue
        out.append(entry)
    return out


def _parse_args(args: list[str]) -> tuple[str, str, bool, bool, str, str]:
    dry_run = False
    now_flag = False
    steps_text = ",".join(DEFAULT_STEPS)
    profile = ""
    pos: list[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--dry-run":
            dry_run = True
        elif a == "--now":
            now_flag = True
        elif a == "--steps":
            if i + 1 >= len(args):
                raise ValueError("--steps 뒤에 단계를 적어 주세요(예: login,settings,project,connect,group)")
            steps_text = args[i + 1]
            i += 1
        elif a == "--profile":   # 번호 없는 계정·Edge(ISSUE-200) — 매니저 키나 표시 이름
            if i + 1 >= len(args):
                raise ValueError("--profile 뒤에 프로필을 적어 주세요(예: 'Profile 5', 'edge:Profile 1')")
            profile = args[i + 1]
            i += 1
        elif a.startswith("--steps="):
            steps_text = a.split("=", 1)[1]
        elif a.startswith("--"):
            raise ValueError(f"알 수 없는 옵션: {a}")
        else:
            pos.append(a)
        i += 1
    group = pos[0].strip() if len(pos) >= 1 else ""
    number = pos[1].strip() if len(pos) >= 2 else ""
    if len(pos) > 2:
        raise ValueError("인자가 너무 많습니다")
    if profile and not number:
        raise ValueError("--profile 은 작업자 이름과 함께 — recruit <그룹> <이름> --profile <프로필>")
    return group, number, dry_run, now_flag, steps_text, profile


def _parse_steps(np, steps_text: str) -> list[str]:
    if hasattr(np, "parse_steps"):
        return np.parse_steps(steps_text)
    steps = [s.strip().lower() for s in steps_text.split(",") if s.strip()]
    if not steps:
        raise ValueError("최소 한 단계를 지정해야 합니다")
    return steps


def _ordered_steps(group: str, steps: list[str]) -> list[str]:
    """그룹 옮기기는 늘 맨 끝, 푸시 확인은 깃허브만 — new_profile.ordered_setup_steps 와 같게(ISSUE-200)."""
    return [s for s in steps if s != "group" and (s != "push" or group == "깃허브")] + (["group"] if "group" in steps else [])


def _append_log(group: str, number: str, parsed: dict[str, tuple[str, str]]) -> None:
    record = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "group": group,
        "number": number,
        "steps": {step: [_scrub(mark), _scrub(desc)] for step, (mark, desc) in parsed.items()},
    }
    path = recruit_log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _print_summary(group: str, number: str, steps: list[str], parsed: dict[str, tuple[str, str]],
                   profile: str = "") -> None:
    who = f'{number} --profile "{profile}"' if profile else number
    if parsed.get("push", ("", ""))[1].startswith("푸시 권한 없음") and "group" in steps:   # new_profile.PUSH_DENIED — 옵시디언으로 이어서 설정함
        print(f"↪ {number}: 깃허브 푸시 권한 없음 → 옵시디언으로")
        group = "옵시디언"
    failed = [s for s in steps if parsed.get(s, ("", ""))[0] == "✗"]
    not_run = [s for s in steps if s not in parsed]
    eyes = [s for s in steps if parsed.get(s, ("", ""))[0] == "👀"]
    group_skipped = parsed.get("group", ("", ""))[0] == "⏭" and "그룹은 그대로 둠" in parsed.get("group", ("", ""))[1]   # new_profile.GROUP_KEPT
    if steps and not group_skipped and not failed and not not_run and not eyes and all(
        parsed.get(s, ("", ""))[0] in ("✔", "⏭") for s in steps
    ):
        print(f"✅ {number} → {group} 준비 끝 — 다음 바퀴 idle 에 나옴")
        return
    if group_skipped:
        print(f"⏭ {number}: 지침·연결이 확인되지 않아 그룹 이동 안 함 — 고친 뒤 --steps project,connect,group 으로 다시")
    for s in eyes:
        desc = _scrub(parsed[s][1])
        print(f"👀 선생님 할 일(보고 '선생님 할 일'에 넣을 것): {number} {desc} "
              f"— 커넥터 OAuth 는 같은 학교 계정으로 선생님 화면에서(👀 함께 일, ISSUE-057)")
    if failed:
        retry_steps = [s for s in steps if parsed.get(s, ("", ""))[0] == "✗" or s not in parsed]
        retry_cmd = f"python foreman.py recruit {group} {who} --steps {','.join(retry_steps)}"
        for s in failed:
            desc = _scrub(parsed[s][1])
            print(f"✗ {s}: {desc} — 다시: {retry_cmd}")
    elif not_run:
        retry_cmd = f"python foreman.py recruit {group} {who} --steps {','.join(not_run)}"
        print(f"✗ 미실행 단계: {','.join(not_run)} — 다시: {retry_cmd}")


def cmd_recruit(args: list[str]) -> None:
    """미분류 계정 하나를 골라 그룹으로 옮기고 new_profile.py setup 을 돌린다."""
    try:
        group, number, dry_run, now_flag, steps_text, profile = _parse_args(args)
    except ValueError as exc:
        print(f"✗ {exc}")
        print(USAGE)
        sys.exit(1)
    if not group:
        print(USAGE)
        sys.exit(1)

    np = _new_profile()
    try:
        steps = _ordered_steps(group, _parse_steps(np, steps_text))
    except ValueError as exc:
        print(f"✗ {exc}")
        sys.exit(1)

    cfg = np.read_shared_config()
    _, instructions = np.group_prompt_config(group, cfg)
    if not instructions:
        print("✗ 그 그룹 지침이 매니저에 없음 — 그룹별 설정에서 먼저")
        sys.exit(1)

    numbers = school_numbers(np.google_env_path())
    cands: list[dict] = []
    if profile:
        chosen = number
        try:
            profile = np.find_profile(profile)[0]
        except np.Stop as exc:
            print(f"✗ {exc}")
            sys.exit(1)
    elif not number:
        state = fm.call("GET", "/api/state")
        cands = unsorted_candidates(state, numbers, cfg)
        if not cands:
            print("미분류에 데려올 계정 없음")
            return
        chosen = cands[0]["number"]
    else:
        if number not in numbers:
            print(f"✗ google.env 에 {number} 번호가 없음")
            sys.exit(1)
        chosen = number

    if dry_run:
        if cands:
            print("후보 상위 5개:")
            for item in cands[:5]:
                mark = " ← 선택" if item["number"] == chosen else ""
                print(f"- {item['number']} ({item['why']}){mark}")
        print(f"고른 번호: {chosen}")
        print(np.format_dry_run_table([chosen], group, steps, cfg))
        return

    if not now_flag and not wait_user_idle():
        print("선생님이 계속 PC 를 쓰는 중 — 나중에 다시")
        return

    np_path = Path(np.__file__).resolve()
    cmd = [sys.executable, str(np_path), "setup", *(["--profile", profile, "--name", chosen] if profile else [chosen]),
           "--group", group, "--steps", ",".join(steps)]
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.run(
        cmd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=1500,
    )
    output = _scrub(proc.stdout or "")
    if output:
        print(output, end="" if output.endswith("\n") else "\n", flush=True)
    if proc.stderr:
        err_text = _scrub(proc.stderr)
        print(err_text, end="" if err_text.endswith("\n") else "\n", file=sys.stderr, flush=True)
    parsed = parse_setup_output(output)
    if proc.returncode != 0 and not any(v[0] == "✗" for v in parsed.values()):
        fail_step = next((s for s in steps if s not in parsed), steps[0])
        parsed[fail_step] = ("✗", f"종료 코드 {proc.returncode}")
    _append_log(group, chosen, parsed)
    _print_summary(group, chosen, steps, parsed, profile)
