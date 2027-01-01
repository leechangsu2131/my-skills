"""Codex·Antigravity 계정을 차례로 써서 긴 작업을 맡긴다."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import sqlite3
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path


def _skill_env():
    shared = next(p / "_shared" for p in Path(__file__).resolve().parents
                  if (p / "_shared" / "skill_env.py").is_file())
    sys.path.insert(0, str(shared))
    from skill_env import data_dir, env_values
    return data_dir, env_values


data_dir, env_values = _skill_env()
SKILL = "util-ai-delegate"
ENGINES = ("codex", "agy")
DEFAULT_STATE = {engine: {"default": {"email": "", "paused_until": None,
                                      "last_used": None, "status": "ok"}}
                 for engine in ENGINES}


def _paths():
    try:
        root = data_dir(SKILL)
    except OSError:
        # 중앙 .env를 읽을 수 없는 PC에서는 표준 로컬 데이터 위치를 쓴다.
        from skill_env import documents_dir
        root = documents_dir() / "my-skills-data" / SKILL
        root.mkdir(parents=True, exist_ok=True)
    return root, root / "state.json"


def _app_home():
    return Path.home() / ".codex"


def _app_threads():
    """Codex 앱 대화 목록(최근 것부터) — ~/.codex/state_*.sqlite 의 threads 표, 읽기만."""
    databases = sorted(_app_home().glob("state_*.sqlite"), key=lambda p: _state_number(p), reverse=True)
    for db in databases:
        try:
            conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT id, rollout_path, cwd, title, updated_at FROM threads WHERE archived=0 ORDER BY updated_at DESC").fetchall()
            conn.close()
            return [{**dict(row), "rollout_path": _clean_win_path(row["rollout_path"]), "cwd": _clean_win_path(row["cwd"])} for row in rows]
        except (sqlite3.Error, OSError):
            continue
    return []


def _state_number(path):
    match = re.search(r"state_(\d+)", path.name)
    return int(match.group(1)) if match else -1


def _clean_win_path(value):
    return value[4:] if isinstance(value, str) and value.startswith("\\\\?\\") else value


def _rollout_len(rollout):
    try:
        return len(Path(rollout).read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError:
        return 0


def _thread_state(rollout, skip=0):
    """대화의 마지막 모양. skip 이 있으면 그 줄 뒤(이번 실행이 새로 쓴 것)만 본다 — 앞의 끊김 기록을 다시 읽지 않게."""
    events = []
    try:
        lines = Path(rollout).read_text(encoding="utf-8", errors="replace").splitlines()[skip:]
    except OSError:
        return "오류", "rollout 파일을 읽을 수 없습니다"
    for line in lines:
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if obj.get("type") != "event_msg":
            continue
        payload = obj.get("payload") or {}
        typ = payload.get("type")
        if typ in ("task_started", "task_complete", "turn_aborted"):
            err = payload.get("error") or {}
            error = err.get("message", "") if isinstance(err, dict) else str(err)
            events.append((typ, error, obj.get("timestamp") or obj.get("time")))
    if not events:
        return ("새 기록 없음" if skip else "오류"), "마지막 작업 상태를 찾을 수 없습니다"
    typ, error, stamp = events[-1]
    if typ == "task_started":
        try:
            started = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if datetime.now(timezone.utc) - started.astimezone(timezone.utc) > timedelta(minutes=30):
                return "멈춤", ""
        except (ValueError, TypeError, AttributeError):
            pass
        return "도는 중", ""
    if typ == "turn_aborted":
        return "오류", error
    if any(term in error.lower() for term in ("usage limit", "try again", "rate limit", "429")):
        return "사용량 끊김", error
    return "끝남", error


def _id_email(auth_path):
    try:
        token = json.loads(Path(auth_path).read_text(encoding="utf-8")).get("tokens", {}).get("id_token", "")
        part = token.split(".")[1]
        payload = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
        return payload.get("email") or "이메일 모름"
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return "이메일 모름"


def _switch_app_account(name):
    root, _ = _paths()
    app = _app_home()
    source = root / "accounts" / "codex" / name / "auth.json"
    target = app / "auth.json"
    if not source.is_file():
        raise ValueError(f"계정 인증 파일이 없습니다: {name}")
    backup = root / "app-auth"
    backup.mkdir(parents=True, exist_ok=True)
    original = backup / "original.json"
    if not original.exists() and target.exists():
        shutil.copy2(target, original)
    same = target.exists() and target.read_bytes() == source.read_bytes()
    if not same and target.exists():
        shutil.copy2(target, backup / f"before-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.json")
    old = target.read_bytes() if target.exists() else None
    try:
        if not same:
            shutil.copy2(source, target)
    except OSError:
        if old is not None:
            target.write_bytes(old)
        raise
    state = _state()
    state["app_account"] = name
    _save(state)
    print(f"앱 계정: {name}({_id_email(target)}) — 열려 있는 Codex 앱은 다시 열어야 바뀐 계정을 쓸 수 있음")
    return 0


def _app_continue(args):
    threads = _app_threads()
    thread = None
    if args.thread:
        thread = next((t for i, t in enumerate(threads, 1) if t["id"] == args.thread or str(i) == args.thread), None)
    else:
        for t in threads:
            text = (str(t.get("title") or "") + " " + _first_user_text(t.get("rollout_path"))).lower()
            if any(word in text for word in ("foreman", "작업반장", "한바퀴")):
                thread = t
                break
    if not thread:
        raise ValueError("이어갈 대화를 찾을 수 없습니다.")
    state_name, err = _thread_state(thread["rollout_path"])
    if state_name == "도는 중":
        print("앱에서 대화가 도는 중이라 이어 쓰지 않았습니다.")
        return 2
    if state_name not in ("사용량 끊김", "끝남", "멈춤"):
        raise ValueError(f"대화 상태를 확인할 수 없습니다: {state_name}")
    prompt = Path(args.prompt_file).read_text(encoding="utf-8-sig") if args.prompt_file else args.prompt
    if not prompt:
        raise ValueError("프롬프트가 비어 있습니다.")
    state = _state()
    current = _current_app_account(state)
    name = args.account or current
    app_auth = _app_home() / "auth.json"
    if state_name == "사용량 끊김" and not args.account and not args.dry_run:   # 지금 앱 계정이 막힌 것 — 언제 풀리는지 적어 둠
        entry = state["codex"].get(current) or {}
        entry["paused_until"] = _resume_time(err, "codex").isoformat(timespec="seconds")
        _save_entry("codex", current, entry)
        state = _state()
    candidates = [name] if args.account or state_name != "사용량 끊김" else []
    if args.switch and not args.account:
        candidates += _next_accounts(state, current, exclude=candidates)[:5]
    if not candidates:
        print("사용량 끊김 — 지금 앱 계정은 막힘. --switch 로 다음 계정, 또는 --account 이름")
        return 3
    if args.dry_run:
        print(f"대화: {thread.get('title') or thread['id']} / 상태: {state_name} / 지금 앱 계정: {current} / 쓸 계정 순서: {', '.join(candidates)}")
        print(f"명령: codex exec resume {thread['id']} {prompt[:80]}")
        if args.restart_app:
            print("앱: 켜져 있으면 끄고 이어 쓴 뒤 다시 켬")
        return 0
    cwd = Path(thread.get("cwd") or "")
    if not cwd.is_dir():
        cwd = Path(__file__).resolve().parents[2]
    if args.restart_app:
        busy = [t for t in threads[:15] if t["id"] != thread["id"] and _thread_state(t["rollout_path"])[0] == "도는 중"]
        if busy:   # 앱을 끄면 그 일이 끊긴다
            print(f"앱에서 다른 대화가 도는 중이라 앱을 끄지 않음: {busy[0].get('title') or busy[0]['id']}")
            return 2
        closed = _quit_app()
        try:
            return _continue_loop(args, thread, candidates, current, prompt, cwd)
        finally:
            if closed:
                _start_app()
    return _continue_loop(args, thread, candidates, current, prompt, cwd)


def _continue_loop(args, thread, candidates, current, prompt, cwd):
    for account in candidates:
        if account != current:
            _switch_app_account(account)
        env = os.environ.copy()
        env["CODEX_HOME"] = str(_app_home())
        before = _rollout_len(thread["rollout_path"])
        out = tempfile.NamedTemporaryFile(prefix="delegate-continue-", delete=False)
        out.close()
        cmd = [_exe("codex", _env_values()), "exec", "resume", "--skip-git-repo-check", "-c", CODEX_REASONING, "--dangerously-bypass-approvals-and-sandbox", "-o", out.name, thread["id"], "-" if len(prompt) > 7000 else prompt]
        code, stdout, stderr = _run_process("codex", cmd, env, cwd, args.timeout, prompt if len(prompt) > 7000 else None)
        try:
            answer = Path(out.name).read_text(encoding="utf-8", errors="replace")
        finally:
            Path(out.name).unlink(missing_ok=True)
        kind = _failure_kind("codex", code, stderr + stdout, answer)
        latest_state, latest_error = _thread_state(thread["rollout_path"], skip=before)
        if "active writer" in (stderr + stdout):   # 앱(VS Code Codex 패널·데스크톱)이 이 대화를 열어 두고 있음 — 계정 탓 아님
            print("이어 쓰지 못함: Codex 앱이 이 대화를 열어 두고 있음(active writer). 앱에서 다른 대화로 옮기거나 "
                  "Codex 패널·앱을 닫은 뒤 다시 — 또는 앱에서 직접 '이어서'(계정은 이미 바꿔 둠, 앱을 다시 열면 그 계정).")
            return 4
        if latest_state == "새 기록 없음" and kind != "quota":   # 대화에 한 줄도 못 씀 — 계정 탓이 아닐 수 있으니 까닭을 보이고 멈춤
            print(f"이어 쓰지 못함(계정 {account}, 종료 {code}): {(stderr or stdout).strip()[-400:]}")
            return code or 1
        if kind == "quota" or latest_state == "사용량 끊김":
            entry = _state()["codex"].get(account, {})
            entry["paused_until"] = _resume_time(latest_error or stderr + stdout, "codex").isoformat(timespec="seconds")
            print(f"계정 {account}: 사용량 끊김 — {(latest_error or stderr).strip()[-160:]}")
            _save_entry("codex", account, entry)
            if not args.switch:
                print("사용량 끊김 — --switch 로 다음 계정")
                return 3
            continue
        entry = _state()["codex"].get(account) or {}
        entry["last_used"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        _save_entry("codex", account, entry)
        print(f"끝 — {thread.get('title') or thread['id']} / 계정 {account} / {latest_state}\n{answer.strip()[-300:]}")
        return code
    print("사용 가능한 다음 계정이 없습니다.")
    return 3


CODEX_APP_ID = "OpenAI.Codex_2p2nqsd0c76g0!App"


def _ps(command, timeout=30):
    try:
        return subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout, creationflags=0x08000000 if os.name == "nt" else 0).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _quit_app():
    """Codex 데스크톱 앱을 완전히 끈다 — 창만 닫으면 트레이에 남아 대화를 붙잡는다(active writer). 켜져 있었으면 True."""
    pids = _ps("Get-Process | Where-Object { $_.Path -like '*\\WindowsApps\\OpenAI.Codex_*' } | ForEach-Object { $_.Id }").split()
    if not pids:
        return False
    _ps("Get-Process | Where-Object { $_.Path -like '*\\WindowsApps\\OpenAI.Codex_*' } | Stop-Process -Force")
    for _ in range(20):
        if not _ps("Get-Process | Where-Object { $_.Path -like '*\\WindowsApps\\OpenAI.Codex_*' } | Select-Object -First 1 -ExpandProperty Id").strip():
            break
        time.sleep(0.5)
    print("앱: Codex 앱을 껐음(이어 쓴 뒤 다시 켬)")
    return True


def _start_app():
    app_id = _ps("(Get-StartApps | Where-Object { $_.AppID -like 'OpenAI.Codex_*!App' } | Select-Object -First 1).AppID").strip() or CODEX_APP_ID
    _ps(f"Start-Process 'shell:AppsFolder\\{app_id}'")
    print("앱: Codex 앱을 다시 켰음 — 그 대화에 이어 쓴 내용이 보임")


def _current_app_account(state):
    """지금 앱(~/.codex)에 로그인된 계정 이름 — 로그인 파일의 이메일로 찾는다(선생님이 앱에서 직접 바꿔도 맞게). 못 찾으면 'default'."""
    root, _ = _paths()
    email = _id_email(_app_home() / "auth.json")
    if email != "이메일 모름":
        for n in state["codex"]:
            if n != "default" and _id_email(root / "accounts" / "codex" / n / "auth.json") == email:
                return n
    return "default"


def _next_accounts(state, current, exclude=()):
    """앱 계정으로 바꿔 쓸 Codex 계정(막힘·로그인 필요·지금 앱 계정과 같은 이메일 빼고, 오래 안 쓴 것부터)."""
    root, _ = _paths()
    now_email = _id_email(_app_home() / "auth.json")
    out = []
    for n, e in state["codex"].items():
        if n in ("default", current) or n in exclude or e.get("status") == "login" or _is_paused("codex", n, e):
            continue
        auth = root / "accounts" / "codex" / n / "auth.json"
        if not auth.is_file() or (now_email != "이메일 모름" and _id_email(auth) == now_email):
            continue
        out.append(n)
    return sorted(out, key=lambda n: state["codex"][n].get("last_used") or "")


def _app_account(args):
    """앱 계정 보기·바꾸기·되돌리기."""
    root, _ = _paths()
    state = _state()
    if args.restore:
        original = root / "app-auth" / "original.json"
        if not original.is_file():
            raise ValueError("되돌릴 원래 앱 계정 백업이 없습니다(바꾼 적 없음).")
        shutil.copy2(original, _app_home() / "auth.json")
        state["app_account"] = "default"
        _save(state)
        print(f"앱 계정: 원래대로({_id_email(_app_home() / 'auth.json')}) — 열려 있는 Codex 앱은 다시 열어야 함")
        return 0
    if args.next or args.name:
        name = args.name
        if args.next:
            current = _current_app_account(state)
            usable = _next_accounts(state, current)
            if not usable:
                raise ValueError("바꿀 수 있는 Codex 계정이 없습니다(모두 막힘·로그인 필요).")
            name = usable[0]
        if name not in state["codex"]:
            raise ValueError(f"등록되지 않은 계정입니다: codex/{name}")
        return _switch_app_account(name)
    print(f"앱 계정: {_current_app_account(state)}({_id_email(_app_home() / 'auth.json')})")
    return 0


def _first_user_text(rollout):
    try:
        for line in Path(rollout).read_text(encoding="utf-8", errors="replace").splitlines():
            obj = json.loads(line)
            payload = obj.get("payload") or {}
            if obj.get("type") == "event_msg" and payload.get("type") == "user_message":
                return str(payload.get("message", ""))[:500]
    except (OSError, ValueError):
        pass
    return ""


def _env_values():
    try:
        return env_values(SKILL)
    except OSError:
        return {}


def _when_unlocked(action, seconds=5):
    """윈도우는 다른 실행이 같은 파일을 읽거나 바꿔 끼우는 순간 PermissionError 를 낸다 — 잠깐씩 기다렸다 다시(ISSUE-128)."""
    end = time.monotonic() + seconds
    while True:
        try:
            return action()
        except PermissionError:
            if time.monotonic() >= end:
                raise
            time.sleep(random.uniform(0.005, 0.03))   # 서로 같은 박자로 부딪히지 않게


def _state():
    _, path = _paths()
    try:
        raw = json.loads(_when_unlocked(lambda: path.read_text(encoding="utf-8")))
    except (FileNotFoundError, ValueError):   # 못 읽은 것을 빈 목록으로 보면 다음 저장이 계정을 다 지운다(ISSUE-128)
        raw = {}
    state = {engine: {} for engine in ENGINES}
    for engine in ENGINES:
        entries = raw.get(engine, {}) if isinstance(raw, dict) else {}
        if isinstance(entries, dict):
            state[engine].update({name: _account_entry(value) for name, value in entries.items()
                                  if isinstance(name, str) and isinstance(value, dict)})
        state[engine].setdefault("default", dict(DEFAULT_STATE[engine]["default"]))
    app = raw.get("app_account") if isinstance(raw, dict) else None   # Codex 앱(~/.codex)에 지금 끼운 계정(continue·app-account)
    if isinstance(app, str) and app:
        state["app_account"] = app
    return state


def _account_entry(value):
    only_pc = value.get("only_pc")
    return {"email": str(value.get("email", "")),
            "paused_until": value.get("paused_until"),
            "last_used": value.get("last_used"),
            "status": value.get("status", "ok"),
            "used_percent": value.get("used_percent"),
            "resets_at": value.get("resets_at"),
            "read_at": value.get("read_at"),   # 사용량을 마지막으로 읽은 시각
            "held": bool(value.get("held")),   # paused_until 이 사람이 pause 로 건 것인가(ISSUE-121)
            "day": value.get("day") if isinstance(value.get("day"), dict) else None,
            "only_pc": only_pc.strip().upper() if isinstance(only_pc, str) and only_pc.strip() else None}


def _this_pc():
    return os.environ.get("COMPUTERNAME", "").strip().upper()


def _sync_default_email(state):
    """Codex 앱(~/.codex/auth.json) 이메일이 default 줄과 다르면 이메일을 맞추고 옛 사용량·막힘을 비운다(ISSUE-110)."""
    email = _id_email(_app_home() / "auth.json")
    if not email or email == "이메일 모름":
        return False
    entry = state["codex"].get("default")
    if not entry or (entry.get("email") or "").strip().lower() == email.strip().lower():
        return False
    entry["email"] = email
    entry["paused_until"] = None
    entry["used_percent"] = None
    entry["resets_at"] = None
    entry["read_at"] = None
    entry["held"] = False
    entry["day"] = None
    entry["only_pc"] = None   # 앱 계정이 바뀌면 전용 표시도 그 계정 것이 아님 — 다시 pin-pc
    _save_entry("codex", "default", entry)
    return True


def _save_entry(engine, name, entry):
    """한 계정 줄만 새로 읽은 상태에 넣어 저장 — 외출 반복과 add·remove 가 동시에 돌아도 서로 덮어쓰지 않게(12-12)."""
    state = _state()
    if name in state[engine] or name == "default":
        state[engine][name] = entry
    _save(state)


def _save(state):
    _, path = _paths()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="state-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
            f.write("\n")
        _when_unlocked(lambda: os.replace(tmp_name, path))
    finally:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass


def _account_dir(engine, name):
    root, _ = _paths()
    return root / "accounts" / engine / name


def _safe_name(name):
    return bool(name and name not in (".", "..") and re.fullmatch(r"[A-Za-z0-9_.-]+", name))


def _parse_time(value):
    if not value:
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.tzinfo is None:
            result = result.replace(tzinfo=timezone.utc)
        return result.astimezone(timezone.utc)
    except (ValueError, TypeError):
        return None


def _quota_config_path():
    """util-chrome-profiles/config_path.py 의 공유 위치 규칙을 읽기 전용으로 따른다."""
    values = _env_values()
    base = values.get("MY_SKILLS_DATA_DIR") or os.environ.get("MY_SKILLS_DATA_DIR")
    if base:
        local = Path(os.path.expandvars(base)).expanduser() / "util-chrome-profiles"
    else:
        local = Path.home() / "Documents" / "my-skills-data" / "util-chrome-profiles"
    drive = (os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive")
             or os.environ.get("OneDriveConsumer"))
    if drive and not base:
        return Path(os.path.expandvars(drive)) / "95. 개인" / "my-skills-data" / "util-chrome-profiles" / "config.json"
    return local / "config.json"


def _quota_pauses():
    try:
        config = json.loads(_quota_config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    value = config.get("quota_pauses", {}) if isinstance(config, dict) else {}
    return value if isinstance(value, dict) else {}


def _is_paused(engine, name, entry, now=None):
    now = now or datetime.now(timezone.utc)
    until = _parse_time(entry.get("paused_until"))
    if until and until > now:
        return until
    # 크롬 프로필 매니저 quota_pauses 는 손으로 적어 틀릴 수 있어 막는 데 쓰지 않는다(12-12 교사: 앱 표시가 정확).
    # 대신 실제 실행 뒤 Codex 기록의 rate_limits 로 paused_until 을 적는다(_read_codex_limits).
    return None


def _setting(name, vals=None):
    """.env 값 하나. 중앙 .env 읽기(skill_env.env_values)는 'UTIL_AI_DELEGATE__' 를 떼고 준다 — 붙은 이름으로 찾으면
    못 찾는다(12-12: 구글 비밀번호를 적었는데 못 읽음). 둘 다 보고, 없으면 환경 변수."""
    vals = _env_values() if vals is None else vals
    full = "UTIL_AI_DELEGATE__" + name
    found = vals.get(name) or vals.get(full) or os.environ.get(full)
    if not found:   # 대소문자 가리지 않음(12-13: 'PW_lee2131m_NAVER_COM')
        want = {name.upper(), full.upper()}
        found = next((v for k, v in vals.items() if k.upper() in want and v), "")
    return found or ""


def _exe(engine, env):
    override = _setting("CODEX_EXE" if engine == "codex" else "AGY_EXE", env)
    if override:
        return override
    if engine == "agy":
        candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe"
        return str(candidate) if candidate.is_file() else (shutil.which("agy") or "agy")
    found = shutil.which("codex")
    if found:
        return found
    # WindowsApps 폴더는 일반 권한으로 목록을 볼 수 없다 → 설치 위치를 Appx 정보로, 안 되면 실행 중인 프로세스로.
    for ps in ("(Get-AppxPackage OpenAI.Codex | Sort-Object Version -Descending | Select-Object -First 1).InstallLocation",
               "(Get-Process codex -ErrorAction SilentlyContinue | Select-Object -First 1).Path"):
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", timeout=20).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            continue
        if not out:
            continue
        candidate = Path(out)
        if candidate.suffix.lower() != ".exe":
            candidate = candidate / "app" / "resources" / "codex.exe"
        if candidate.is_file():
            return str(candidate)
    return "codex"


# 계정마다 CODEX_HOME 이 따로라 그 config.toml 에 생각 수준이 없으면 'reasoning effort: none' 으로 돈다 —
# 그러면 파일 몇 개 읽고 30초 만에 '못 했습니다'로 끝냄(ISSUE-113, 12-22). 앱 기본 계정(default)만 high 였음.
CODEX_REASONING = 'model_reasoning_effort="high"'


def _command(engine, exe, prompt, workdir, writable, timeout, temp_output, env, full=False):
    if engine == "codex":
        cmd = [exe, "exec", "--skip-git-repo-check", "-c", CODEX_REASONING]
        # --full: 보호 장치 없이(이 PC 의 9222 Chrome·네트워크·명령 모두). 교사 결정 2026-12-12 편의 우선.
        cmd += ["--dangerously-bypass-approvals-and-sandbox"] if full else ["-s", "workspace-write" if writable else "read-only"]
        if workdir:
            cmd += ["-C", str(workdir)]
        cmd += ["-o", str(temp_output), "-" if len(prompt) > 7000 else prompt]
        return cmd, env, workdir, prompt if len(prompt) > 7000 else None
    cmd = [exe, "-p", prompt, "--print-timeout", f"{timeout}s", "--output-format", "text"]
    if full:
        cmd += ["--dangerously-skip-permissions"]
    elif writable:
        cmd += ["--mode", "accept-edits"]
    if workdir:
        cmd += ["--add-dir", str(workdir)]
    return cmd, env, workdir, None


def _codex_stdin_supported(exe, env):
    """설치된 Codex 도움말에서 '-'가 표준 입력이라는 설명을 확인한다."""
    try:
        result = subprocess.run([exe, "exec", "--help"], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=15, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return False
    help_text = (result.stdout or "") + "\n" + (result.stderr or "")
    return result.returncode == 0 and "stdin" in help_text.lower() and re.search(r"(?:prompt|stdin).{0,100}[-]", help_text, re.I | re.S) is not None


AGY_MISSING_WAIT = 5    # agy.exe 는 돌던 중에 사라졌다 돌아온다(스스로 새 판으로 바꿈, 12-23 확인) — 기다렸다 다시(ISSUE-114)
AGY_MISSING_TRIES = 8


# 작업자는 한 단계 뒤(BELOW_NORMAL, 자식 pytest 도 물려받음) — PC 가 바빠도 매니저 화면이 먼저(ISSUE-252)
BELOW_NORMAL = 0x00004000 if os.name == "nt" else 0


def _run_process(engine, cmd, env, cwd, timeout, input_data=None):
    for _ in range(AGY_MISSING_TRIES if engine == "agy" else 0):
        if not os.path.isabs(str(cmd[0])) or os.path.exists(cmd[0]):
            break
        time.sleep(AGY_MISSING_WAIT)
    try:
        # 입력이 없으면 stdin 을 닫는다 — 열린 채면 codex exec 가 표준 입력을 끝까지 기다리며 멈춘다.
        extra = {"input": input_data} if input_data is not None else {"stdin": subprocess.DEVNULL}
        if os.name == "nt":   # 검은 창이 잠깐씩 떴다 꺼지지 않게(12-12 교사: '뭐가 자꾸 떴다 꺼짐')
            extra["creationflags"] = 0x08000000   # CREATE_NO_WINDOW
            if cmd[1:2] not in (["usage"], ["update"], ["login"]):   # 작업자를 돌리는 것만
                extra["creationflags"] |= BELOW_NORMAL
        result = subprocess.run(cmd, **extra, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=timeout, cwd=str(cwd) if cwd else None, env=env)
        return result.returncode, result.stdout or "", result.stderr or ""
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or ""
        err = exc.stderr or ""
        if isinstance(out, bytes):
            out = out.decode("utf-8", errors="replace")
        if isinstance(err, bytes):
            err = err.decode("utf-8", errors="replace")
        return 124, out, err + f"\n시간 초과 ({timeout}초)"
    except OSError as exc:
        return 127, "", str(exc)


def _codex_home(name):
    return Path.home() / ".codex" if name == "default" else _account_dir("codex", name)


def _read_codex_limits(name, since):
    """실행 뒤 그 계정 sessions 의 가장 새 기록에서 마지막 rate_limits(사용 %, 다시 차는 시각)를 읽는다."""
    files = [f for f in (_codex_home(name) / "sessions").rglob("rollout-*.jsonl") if f.stat().st_mtime >= since - 5]
    if not files:
        return None
    latest = None
    for line in max(files, key=lambda f: f.stat().st_mtime).read_text(encoding="utf-8", errors="replace").splitlines():
        if '"rate_limits"' not in line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        stack = [obj]
        while stack:
            cur = stack.pop()
            if isinstance(cur, dict):
                if isinstance(cur.get("rate_limits"), dict):
                    latest = cur["rate_limits"]
                stack.extend(cur.values())
            elif isinstance(cur, list):
                stack.extend(cur)
    primary = (latest or {}).get("primary") or {}
    if "used_percent" not in primary:
        return None
    resets = primary.get("resets_at")
    return {"used_percent": float(primary["used_percent"]),
            "resets_at": datetime.fromtimestamp(resets, timezone.utc).isoformat(timespec="seconds") if resets else None,
            "reached": bool(latest.get("rate_limit_reached_type"))}


CODEX_LIVE_TIMEOUT = 40


def _parse_codex_live(result, now=None):
    """`account/rateLimits/read` 답 → {used_percent, resets_at, reached}. 아직 첫 대화를 안 보낸 계정은 '다시 참'이 늘
    '지금부터 30일 뒤'로 밀리므로 resets_at 을 비운다 — 적어 두면 `start` 가 이미 시작한 계정으로 보고 건너뛴다(ISSUE-118)."""
    limits = (result or {}).get("rateLimits") or {}
    primary = limits.get("primary") or {}
    if primary.get("usedPercent") is None:
        return None
    now = now or datetime.now(timezone.utc)
    used = float(primary["usedPercent"])
    resets = datetime.fromtimestamp(primary["resetsAt"], timezone.utc) if primary.get("resetsAt") else None
    window = timedelta(minutes=primary.get("windowDurationMins") or 43200)
    if resets and used < 1 and resets >= now + window - timedelta(minutes=2):
        resets = None
    return {"used_percent": used, "resets_at": resets.isoformat(timespec="seconds") if resets else None,
            "reached": bool(limits.get("rateLimitReachedType"))}


def _read_codex_live(name, exe):
    """그 계정의 지금 사용량을 Codex 앱 서버에 물어본다 — 대화를 안 보내므로 사용량이 안 든다(ISSUE-118).
    (읽은 값 또는 None, 못 읽은 까닭)."""
    if not (_codex_home(name) / "auth.json").is_file():
        return None, "로그인 안 됨"
    env = os.environ.copy()
    env["CODEX_HOME"] = str(_codex_home(name))
    try:
        proc = subprocess.Popen([exe, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, env=env, text=True, encoding="utf-8", errors="replace",
                                creationflags=0x08000000 if os.name == "nt" else 0)
    except OSError as exc:
        return None, str(exc)
    timer = threading.Timer(CODEX_LIVE_TIMEOUT, proc.kill)   # 답이 없으면 끊는다 — 아래 읽기가 끝난다
    timer.start()

    def send(message):
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()

    try:
        send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "util-ai-delegate", "version": "1"}}})
        for line in proc.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if message.get("id") == 1:
                send({"method": "initialized"})
                send({"id": 2, "method": "account/rateLimits/read"})
            elif message.get("id") == 2:
                if message.get("error"):
                    text = str(message["error"].get("message") or "")
                    return None, "다시 로그인 필요" if "401" in text else text[:120]
                return _parse_codex_live(message.get("result")), "사용량 칸이 빔"
        return None, "답 없음"
    except (OSError, ValueError) as exc:
        return None, str(exc)
    finally:
        timer.cancel()
        proc.kill()
        proc.wait()
        for stream in (proc.stdin, proc.stdout):
            with contextlib.suppress(OSError):
                stream.close()


def _refresh_codex(names):
    """코덱스 계정마다 지금 사용량을 읽어 적는다. (읽은 계정 줄, 못 읽은 ['이름(까닭)', …])(ISSUE-118)."""
    exe, failed, done = _exe("codex", _env_values()), [], []
    with ThreadPoolExecutor(4) as pool:
        for name, (limits, why) in zip(names, pool.map(lambda n: _read_codex_live(n, exe), names)):
            entry = _state()["codex"].get(name)   # 읽는 동안 다른 실행이 고쳤을 수 있다
            if not limits:
                failed.append(f"{name}({why})")
            elif entry:
                _apply_limits("codex", entry, limits)
                if entry.get("status") == "login":   # 읽혔으면 로그인된 것 — 두면 start·자동 선택에서 계속 빠진다(ISSUE-127)
                    entry["status"] = "ok"
                _save_entry("codex", name, entry)
                done.append(entry)
    return done, failed


def _agy_home_env(name, env):
    """agy 계정 나누기: 등록 계정은 가짜 홈 폴더 + 파일 토큰(12-12 확인 — 그 폴더에선 '로그인 안 됨'으로 따로 보임)."""
    if name == "default":
        return env
    home = _account_dir("agy", name) / "home"
    home.mkdir(parents=True, exist_ok=True)
    # USERPROFILE 을 바꾸면 '내 문서'도 따라 바뀐다 — 진짜 위치를 넘겨 기록이 가짜 홈에 남지 않게(ISSUE-122)
    from skill_env import documents_dir
    env.setdefault("MY_SKILLS_DOCUMENTS", str(documents_dir()))
    env.update(USERPROFILE=str(home), HOME=str(home), AGY_CLI_FORCE_FILE_TOKEN_STORAGE="1")
    return env


SHARED_BEGIN = "<!-- my-skills 공용 지식: util-ai-delegate 가 실행 때마다 맞춤(SHARED_AGENTS.md), 이 줄 사이는 고치지 말 것 -->"
SHARED_END = "<!-- /my-skills 공용 지식 -->"


def _global_instructions_path(engine, name):
    """그 계정이 읽는 전역 지침 파일 — Codex: <CODEX_HOME>/AGENTS.md, Antigravity: <홈>/.gemini/GEMINI.md."""
    if engine == "codex":
        base = Path.home() / ".codex" if name == "default" else _account_dir("codex", name)
        return base / "AGENTS.md"
    home = Path.home() if name == "default" else _account_dir("agy", name) / "home"
    return home / ".gemini" / "GEMINI.md"


def merge_shared_block(text, block):
    """전역 지침 글에 공용 지식 묶음을 넣거나 바꾼다 — 묶음 밖(사람이 쓴 것)은 그대로(ISSUE-009)."""
    body = f"{SHARED_BEGIN}\n{block.strip()}\n{SHARED_END}"
    if SHARED_BEGIN in text and SHARED_END in text:
        head, rest = text.split(SHARED_BEGIN, 1)
        tail = rest.split(SHARED_END, 1)[1]
        return head + body + tail
    return (text.rstrip() + "\n\n" if text.strip() else "") + body + "\n"


def _share_knowledge(engine, name):
    """계정 폴더가 달라도 같은 공용 지식 안내를 읽게 — 교사 12-13 '로그인 때문에 폴더를 나눈 건 이해하지만 지식은 함께 쌓이길'."""
    src = Path(__file__).with_name("SHARED_AGENTS.md")
    try:
        block = src.read_text(encoding="utf-8")
        path = _global_instructions_path(engine, name)
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        new = merge_shared_block(old, block)
        if new != old:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(new, encoding="utf-8")
    except OSError:
        pass   # 지침 못 넣어도 일은 맡긴다


def _parse_agy_usage(text):
    """`agy usage` 출력 'Gemini Models\\tWeekly Limit Remaining\\t6%\\t2026-12-18T22:00:57Z' → 첫 줄(기본 모델)."""
    for line in text.splitlines():
        match = re.search(r"Remaining\s+(\d+(?:\.\d+)?)%\s*(\S+)?", line)
        if match:
            resets = _parse_time(match.group(2)) if match.group(2) else None
            return {"used_percent": 100 - float(match.group(1)),
                    "resets_at": resets.isoformat(timespec="seconds") if resets else None}
    return None


def _read_agy_limits(name):
    env = _agy_home_env(name, os.environ.copy())
    code, out, err = _run_process("agy", [_exe("agy", _env_values()), "usage"], env, None, 60)
    return _parse_agy_usage(out + "\n" + err) if code == 0 else None


def _update_agy():
    """여러 개를 함께 돌리기 전에 혼자 새 판으로 바꿔 둔다. 돌던 것들이 저마다 바꾸려 들면 agy.exe 가 1분 넘게 사라지고
    옛 판으로 되돌아가 다음에 또 받는다(ISSUE-114). 새 판이 없으면 2초."""
    code, out, err = _run_process("agy", [_exe("agy", _env_values()), "update"], os.environ.copy(), None, 300)
    if code != 0:
        print(f"⚠ 안티그래비티 새 판 확인 실패({code}): {(out + err).strip()[-200:]}")


def _read_agy_all(names):
    """여러 계정 남은 양을 넷씩 함께 읽는다 — 하나씩이면 42개에 3분 넘게 걸림. (이름, 읽은 값 또는 None) 차례대로."""
    with ThreadPoolExecutor(4) as pool:
        yield from zip(names, pool.map(_read_agy_limits, names))


def _agy_signed_in_email(name="default"):
    env = _agy_home_env(name, os.environ.copy())
    _, out, err = _run_process("agy", [_exe("agy", _env_values()), "login", "--status"], env, None, 60)
    match = re.search(r"Signed in as (\S+@\S+?)\s", out + err + " ")
    return match.group(1).lower() if match else ""


# 안티그래비티 하루 몫(교사 결정 12-12): 계정 하나의 주간 양이 적어서 계정마다 나눠 쓰지 않고, 계정을 통째로 쓰되
# 하루에 '새로 여는 계정 수'를 묶는다. 쓸 수 있는 계정 N개 → 평일 2N/9개·주말 4N/9개(내림, 최소 1)
# (교사 12-22 "많이 생겨서 제한 늘려야겠다" — 12-12 의 N/9·2N/9 를 두 배로. 45개면 평일 10·주말 20).
# 이번 주에 이미 쓰기 시작한 계정(남은 양이 다시 차기 전에 버려질 몫)은 '새로 여는' 것이 아니라 몫에 안 셈.
# .env UTIL_AI_DELEGATE__AGY_ACCOUNTS_PER_DAY / ..._WEEKEND 로 고정 가능.
AGY_SPENT = 99          # 남은 1% 이하는 다 쓴 것으로 본다(크롬 프로필 매니저 '다 씀' 표시와 같은 기준)


AGY_LOW_LEFT = 15       # 남은 %가 이보다 적은 계정은 연 계정 가운데 맨 뒤(ISSUE-117)


def _agy_low(entry, now=None):
    """곧 막힐 계정인가 — 남은 2%짜리부터 골라 긴 일이 시작하자마자 끊기던 것(12-24). 이미 다시 찼을 시각이면 아니다."""
    now = now or datetime.now(timezone.utc)
    resets = _parse_time(entry.get("resets_at"))
    return bool(resets and resets > now and 100 - (entry.get("used_percent") or 0) < AGY_LOW_LEFT)


def _agy_accounts_per_day(usable, now_local=None):
    now_local = now_local or datetime.now()
    weekend = now_local.weekday() >= 5
    raw = _setting("AGY_ACCOUNTS_PER_DAY" + ("_WEEKEND" if weekend else ""))
    try:
        if raw:
            return max(0, int(raw))
    except ValueError:
        pass
    return max(1, (usable * (4 if weekend else 2)) // 9)


def _agy_day_used(entry, used_percent, today=None):
    """오늘 이 계정이 쓴 %. 그날 처음 본 사용량을 기준으로 잡고, 주간 초기화로 줄었으면 다시 잡는다."""
    today = today or datetime.now().strftime("%Y-%m-%d")
    day = entry.get("day") or {}
    if day.get("date") != today or used_percent < (day.get("start") or 0):
        entry["day"] = {"date": today, "start": used_percent}
    return used_percent - entry["day"]["start"]


def _agy_open_this_week(entry, now=None):
    """이번 주(다시 차기 전)에 이미 쓰기 시작한 계정인가 — 남은 몫은 안 쓰면 버려지니 하루 몫에 안 센다(교사 12-22)."""
    now = now or datetime.now(timezone.utc)
    resets = _parse_time(entry.get("resets_at"))
    return bool((entry.get("used_percent") or 0) >= 1 and resets and resets > now)


def _agy_started_today(entry, today=None):
    """오늘 이미 연(쓰기 시작한) 계정인가 — 오늘 쓴 %가 있거나 오늘 돌린 적이 있으면."""
    today = today or datetime.now().strftime("%Y-%m-%d")
    day = entry.get("day") or {}
    if day.get("date") == today and (entry.get("used_percent") or 0) - (day.get("start") or 0) >= 1:
        return True
    last = _parse_time(entry.get("last_used"))
    return bool(last and last.astimezone().strftime("%Y-%m-%d") == today)


def _apply_limits(engine, entry, limits):
    """방금 읽은 사용량을 계정 줄에 적는다. 다 썼으면 True.
    남아 있으면 막힘을 풀되, 사람이 `pause` 로 건 것(held)은 그날까지 그대로 둔다(ISSUE-121)."""
    now = datetime.now(timezone.utc)
    entry.update(used_percent=limits["used_percent"], resets_at=limits["resets_at"], read_at=now.isoformat(timespec="seconds"))
    spent = limits["used_percent"] >= (AGY_SPENT if engine == "agy" else 100) or bool(limits.get("reached"))
    until = _parse_time(entry.get("paused_until"))
    held = bool(entry.get("held") and until and until > now)
    if spent and limits["resets_at"]:
        if not held or _parse_time(limits["resets_at"]) > until:
            entry.update(paused_until=limits["resets_at"], held=False)
        return True
    if not held:
        entry.update(paused_until=None, held=False)
    return False


def _sync_manager(engine, entry):
    return bool(_sync_many([(engine, entry)]))


def _sync_many(rows):
    """크롬 프로필 매니저 칸을 실제 사용량에 맞춘다 — 쓸 때마다 최신화(교사 12-12). 값이 바뀐 칸 수를 돌려준다.
    코덱스: 수치 = 남은 %, 날짜 = 다시 차는 시각. 안티그래비티: 다 썼으면 ⏸ 다시 차는 시각, 남았으면 quota_left 에 남은 %·다시 차는 시각.
    quota_read 에는 읽은 시각. **방금 읽은 계정만** 넘긴다 — 두 PC 가 같은 설정을 써서 옛 값을 적으면 맞는 값을 덮는다(ISSUE-121).
    매니저는 설정 파일이 바뀌면 다른 PC 변경처럼 합쳐 받아들인다."""
    path = _quota_config_path()
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    changed, touched = 0, False
    for engine, entry in rows:
        result = _sync_row(config, engine, entry)
        touched = touched or result is not None
        changed += bool(result)
    if not touched:
        return 0
    if os.environ.get("PYTEST_CURRENT_TEST") and not str(path.resolve()).lower().startswith(
            str(Path(tempfile.gettempdir()).resolve()).lower()):
        raise RuntimeError("시험이 진짜 공유 설정에 쓰려 함")   # 시험은 임시 폴더 대역만(ISSUE-153)
    fd, tmp_name = tempfile.mkstemp(prefix="config-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        os.replace(tmp_name, path)
    except OSError:
        return 0
    finally:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
    return changed


def _sync_row(config, engine, entry):
    """설정(메모리)에 계정 하나를 적는다. 값이 바뀌면 True, 읽은 시각만 바뀌면 False, 손댈 것이 없으면 None."""
    email = (entry.get("email") or "").strip().lower()
    used = entry.get("used_percent")
    if not email or used is None:
        return None
    memo = {str(v).strip().lower(): k for k, v in (config.get("memo_accounts") or {}).items() if isinstance(v, str)}
    svc = "codex" if engine == "codex" else "antigravity"
    key = memo.get(email) or f"acct:{email}"
    known = [config.get("profile_options"), config.get("quota_scores"), *(config.get("quota_pauses") or {}).values()]
    if not any(key in (part or {}) for part in known) and any(f"edge:{key}" in (part or {}) for part in known):
        key = f"edge:{key}"   # 엣지에만 있는 계정 — 크롬 이름으로 적으면 없는 칸이 새로 생긴다(ISSUE-118)
    options = (config.get("profile_options") or {}).get(key) or {}
    if svc in (options.get("unavailable_services") or []):
        return None   # × 표시한 계정은 건드리지 않는다
    pauses = config.setdefault("quota_pauses", {}).setdefault(svc, {})
    scores = config.setdefault("quota_scores", {})
    lefts = config.setdefault("quota_left", {}).setdefault(svc, {}) if svc == "antigravity" else {}
    before = (pauses.get(key), scores.get(key), lefts.get(key))
    reset = _parse_time(entry.get("resets_at"))
    reset_local = reset.astimezone().strftime("%Y-%m-%dT%H:%M") if reset else None
    if svc == "codex":
        scores[key] = max(0, min(100, round(100 - used)))
        if reset_local:
            pauses[key] = reset_local
        elif used < 100:   # 아직 첫 대화 전이라 다시 차는 날이 없다 — 지난달 날짜를 남기지 않는다(ISSUE-118)
            pauses.pop(key, None)
    else:   # 안티그래비티: 다 씀이면 ⏸ 날짜, 아니면 '남음 + 날짜'(quota_left) — 조금 남을 수도 있어서(교사 12-12)
        if used >= AGY_SPENT and reset_local:
            pauses[key] = reset_local
            lefts.pop(key, None)
        else:
            until = _parse_time(entry.get("paused_until")) if entry.get("held") else None
            if until and until > datetime.now(timezone.utc):   # 사람이 건 쉬기(ISSUE-121)
                pauses[key] = until.astimezone().strftime("%Y-%m-%dT%H:%M")
            else:
                pauses.pop(key, None)
            if reset_local:
                lefts[key] = {"left": max(0, round(100 - used)), "resets": reset_local}
    values_changed = (pauses.get(key), scores.get(key), lefts.get(key)) != before
    read = _parse_time(entry.get("read_at"))
    stamp = read.astimezone().strftime("%Y-%m-%dT%H:%M") if read else None
    reads = config.setdefault("quota_read", {}).setdefault(svc, {})
    if not values_changed and reads.get(key) == stamp:
        return None
    if stamp:
        reads[key] = stamp
    return values_changed


def _error_tail(stdout, stderr):
    """실패 까닭은 CLI 가 끝에 적는 줄에서만 찾는다. 전체 출력에는 맡긴 일에서 읽은 코드·문서(파일.py:401,
    'rate limit' 같은 글)가 섞여, 시간 초과가 '로그인 안 됨'·'사용량 막힘'으로 읽힌다(ISSUE-017)."""
    return "\n".join("\n".join([line for line in part.splitlines() if line.strip()][-20:])[-3000:]
                     for part in (stdout, stderr))


def _has_status(code, words, low):
    """'401'·'429' 는 상태 번호로 쓰인 것만(줄 번호·개수 제외)."""
    return re.search(rf"\b(?:http|status|error|code)\b\W{{0,10}}{code}\b|\b{code}\W{{0,3}}(?:{words})", low) is not None


def _failure_kind(engine, code, text, response=""):
    # 정상 종료에 답이 있으면 성공 — 답 안에 '429'·'rate limit' 같은 말이 있어도 막힘으로 보지 않는다.
    if code == 0 and response.strip():
        return "ok"
    low = text.lower()
    # 사람 없이 돌릴 때 명령 권한을 물을 수 없어 거절됨 — 이 엔진의 다른 계정도 똑같으니 다음 엔진으로(ISSUE-008)
    if "headless mode cannot prompt" in low or "auto-denied" in low:
        return "denied"
    if (any(s in low for s in ("not logged in", "not signed in", "login required", "please log in", "unauthorized"))
            or _has_status(401, "unauthorized", low)):
        return "login"
    quota_terms = ("usage limit", "rate limit", "too many requests", "try again in", "resets") if engine == "codex" else ("quota", "resource_exhausted", "rate limit", "weekly limit", "limit reached", "exhausted")
    if any(s in low for s in quota_terms) or _has_status(429, "too many", low):
        return "quota"
    return "error"   # 정상 종료라도 답이 비었으면 실패 — 12-13 안티그래비티가 7초 만에 빈 답으로 '성공' 처리됨(ISSUE-008)


def _resume_time(text, engine, now=None):
    now = now or datetime.now(timezone.utc)
    # ISO timestamp
    match = re.search(r"\b20\d{2}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)?", text)
    if match:
        candidate = _parse_time(match.group(0))
        if candidate and candidate > now:
            return candidate
    match = re.search(r"in\s+(?=\d)(?:(\d+)\s*days?\s*)?(?:(\d+)\s*hours?\s*)?(?:(\d+)\s*minutes?)?", text, re.I)
    if match and any(match.groups()):
        return now + timedelta(days=int(match.group(1) or 0), hours=int(match.group(2) or 0), minutes=int(match.group(3) or 0))
    # Codex: 'try again at Dec 31st, 2026 2:17 PM' (이 PC 시각) — 아래 '시:분' 만 보면 내일로 잘못 읽는다(12-12 176)
    match = re.search(r"at\s+([A-Z][a-z]{2})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d{2})\s+(\d{1,2}):(\d{2})\s*(AM|PM)", text)
    if match:
        try:
            local = datetime.strptime(f"{match.group(1)} {match.group(2)} {match.group(3)} {match.group(4)}:{match.group(5)} {match.group(6).upper()}",
                                      "%b %d %Y %I:%M %p")
            candidate = local.astimezone(timezone.utc)
            if candidate > now:
                return candidate
        except ValueError:
            pass
    match = re.search(r"at\s+(\d{1,2}):(\d{2})\s*(AM|PM)", text, re.I)
    if match:
        hour = int(match.group(1)) % 12 + (12 if match.group(3).upper() == "PM" else 0)
        candidate = now.replace(hour=hour, minute=int(match.group(2)), second=0, microsecond=0)
        if candidate <= now:
            candidate += timedelta(days=1)
        return candidate
    return now + timedelta(hours=24)


def _run(args):
    state = _state()
    _sync_default_email(state)
    prompt = Path(args.prompt_file).read_text(encoding="utf-8-sig") if args.prompt_file else args.prompt
    if not prompt:
        raise ValueError("프롬프트가 비어 있습니다.")
    base_prompt = prompt
    # 안티그래비티 먼저: 주 단위라 안 쓰면 버려진다(교사 결정 12-12). 막히면 Codex 로.
    # 고치는 일(--write)은 Codex 먼저(월 단위로 넉넉, 고쳐 가며 부리기), 가벼운·반복·실행 일은 Antigravity 먼저(주 단위라 안 쓰면 버려짐) — 교사 결정 12-13
    engines = [args.engine] if args.engine != "auto" else (["codex", "agy"] if args.write else ["agy", "codex"])
    now = datetime.now(timezone.utc)
    this_pc = _this_pc()
    choices = []
    pauses = {}
    for engine in engines:
        entries = state[engine]
        names = [args.account] if args.account else list(entries)
        for name in names:
            if name not in entries:
                continue
            only_pc = (entries[name].get("only_pc") or "").strip().upper()
            if only_pc and only_pc != this_pc and not args.account:
                continue  # 다른 PC 전용 계정은 자동 선택에서 뺀다(ISSUE-110) — --account 로 직접 주면 씀
            until = _is_paused(engine, name, entries[name], now)
            if until:
                pauses[f"{engine}/{name}"] = until
                continue
            if entries[name].get("status") == "login" and not args.account:
                continue  # 로그인 안 된 계정은 자동 선택에서 뺀다(안 쓴 계정이라 맨 앞에 와서 매번 헛돎) — add 로 다시 로그인
            opened = 0 if engine == "agy" and (_agy_started_today(entries[name]) or _agy_open_this_week(entries[name], now)) else 1   # 오늘·이번 주에 연 계정부터 마저 쓴다
            pinned = 0 if only_pc and only_pc == this_pc else 1   # 이 PC 전용 계정은 같은 엔진 안에서 맨 앞(ISSUE-110)
            low = 1 if engine == "agy" and _agy_low(entries[name], now) else 0   # 버리지는 않는다 — 넉넉한 계정 다음, 새 계정을 열기 전
            choices.append((engine, name, entries[name].get("last_used") or "", 0 if name == "default" else 1, opened, pinned, low))
    choices.sort(key=lambda row: (engines.index(row[0]), row[5], row[4], row[6], row[2], row[3]))
    if not choices:
        print("사용 가능한 계정이 없습니다.", file=sys.stderr)
        if pauses:
            for key, until in sorted(pauses.items()):
                print(f"{key}: {until.astimezone().isoformat(timespec='minutes')}까지 막힘", file=sys.stderr)
        return 3
    root, _ = _paths()
    logdir = root / "runs"
    logdir.mkdir(parents=True, exist_ok=True)
    usable = [n for n, e in state["agy"].items() if e.get("status") != "login"]
    per_day = _agy_accounts_per_day(len(usable))
    denied = set()   # 권한 거절된 엔진 — 같은 엔진 다른 계정도 똑같이 막히니 건너뜀
    for engine, name, *_ in choices:
        if engine in denied:
            continue
        entry = state[engine][name]
        if engine == "agy":
            if not (_agy_started_today(entry) or _agy_open_this_week(entry)):   # 새 계정을 여는 것은 오늘 몫 안에서만
                opened_today = sum(_agy_started_today(state["agy"][n]) for n in usable)
                if opened_today >= per_day:
                    # 하루 몫은 막는 벽이 아니라 경고(교사 결정 2026-12-15 "경고 정도만 하고 내가 괜찮다 하면 더 써도 된다")
                    if not getattr(args, "over_daily", False):
                        print(f"⚠ agy/{name}: 오늘 안티그래비티 몫(계정 {per_day}개) 다 씀 — 선생님께 여쭤 괜찮다 하시면 --over-daily 를 붙여 다시", file=sys.stderr)
                        continue
                    print(f"⚠ agy/{name}: 오늘 몫(계정 {per_day}개)을 넘겨 새 계정을 엶(--over-daily, 선생님 허락)", file=sys.stderr)
            limits = _read_agy_limits(name)   # 쓰기 전에 남은 양을 본다
            if limits:
                _agy_day_used(entry, limits["used_percent"])
        else:   # 코덱스도 쓰기 전에 — 다른 PC·앱에서 다 쓴 계정에 맡기지 않게(ISSUE-121)
            limits, _ = _read_codex_live(name, _exe(engine, _env_values()))
        if limits:
            spent = _apply_limits(engine, entry, limits)
            _sync_manager(engine, entry)
            if spent:
                _save_entry(engine, name, entry)
                pauses[f"{engine}/{name}"] = _parse_time(entry["paused_until"])
                continue
        run_env = os.environ.copy()
        run_env.update(_env_values())
        account_dir = _account_dir(engine, name)
        if engine == "codex" and name != "default":
            run_env["CODEX_HOME"] = str(account_dir)
        elif engine == "agy":
            _agy_home_env(name, run_env)
        _share_knowledge(engine, name)
        exe = _exe(engine, _env_values())
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        log = logdir / f"{stamp}-{engine}-{name}.log"
        with tempfile.NamedTemporaryFile(prefix="delegate-", suffix=".txt", dir=logdir, delete=False) as f:
            output_path = Path(f.name)
        actual_prompt = prompt
        prompt_file = None
        if engine == "agy" and len(prompt) > 7000:
            prompt_root = Path(args.cd) if args.cd else Path.cwd()
            prompt_root.mkdir(parents=True, exist_ok=True)
            fd, prompt_name = tempfile.mkstemp(prefix=".ai-delegate-prompt-", suffix=".txt", dir=prompt_root)
            os.close(fd)
            prompt_file = Path(prompt_name)
            prompt_file.write_text(prompt, encoding="utf-8")
            actual_prompt = f"Read and follow the full task in this UTF-8 file: {prompt_file}"
        if engine == "codex" and len(actual_prompt) > 7000 and not _codex_stdin_supported(exe, run_env):
            print("이 Codex 버전은 긴 프롬프트 표준 입력을 확인하지 못했습니다. --prompt-file로 더 짧은 파일 참조를 사용하거나 CLI 도움말을 확인하세요.", file=sys.stderr)
            return 2
        cmd, run_env, cwd, input_data = _command(engine, exe, actual_prompt, args.cd, args.write, args.timeout, output_path, run_env, args.full)
        started = time.monotonic()
        code, stdout, stderr = _run_process(engine, cmd, run_env, cwd, args.timeout, input_data)
        seconds = time.monotonic() - started
        captured = stdout + ("\n[stderr]\n" + stderr if stderr else "")
        log.write_text(captured, encoding="utf-8")
        response = output_path.read_text(encoding="utf-8", errors="replace") if engine == "codex" and output_path.exists() else stdout
        captured += "\n[answer]\n" + response if response else ""
        try:
            output_path.unlink()
        except OSError:
            pass
        if prompt_file:
            try:
                prompt_file.unlink()
            except OSError:
                pass
        errors = _error_tail(stdout, stderr)
        kind = _failure_kind(engine, code, errors, response)
        entry["last_used"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if engine == "codex":
            limits = _read_codex_limits(name, time.time() - seconds)
        else:
            limits = _read_agy_limits(name)
        if limits:
            if _apply_limits(engine, entry, limits) and kind == "error":
                kind = "quota"
            _sync_manager(engine, entry)
        if kind == "login":
            entry["status"] = "login"
            _save_entry(engine, name, entry)
            continue
        entry["status"] = "ok" if kind == "ok" else kind
        if kind == "quota":
            until = _parse_time(entry.get("paused_until")) or _resume_time(errors, engine)
            entry["paused_until"] = until.isoformat(timespec="seconds")
            if engine == "codex" and not limits:   # 기록에 사용량이 없으면 '다 씀 + 오류에 적힌 시각'으로 매니저를 맞춘다
                entry.update(used_percent=100.0, resets_at=entry["paused_until"], read_at=entry["last_used"])
                _sync_manager(engine, entry)
            _save_entry(engine, name, entry)
            pauses[f"{engine}/{name}"] = until
            if stdout.strip():   # 하다 멈춘 계정의 진행을 다음 계정에 넘긴다 — 처음부터 다시 하며 같은 글을 또 보내지 않게(12-12, 169 에 15번)
                prompt = (base_prompt + f"\n\n[앞 계정({engine}/{name})이 사용량이 다 되어 도중에 멈췄다. 그때까지 한 일(끝부분):]\n"
                          + stdout.strip()[-4000:] + "\n[이미 한 일·이미 보낸 글은 다시 하지 말고, 남은 일만 이어서 끝내라.]")
            continue
        if kind == "ok":
            if (entry.get("used_percent") or 0) < 100:
                entry["paused_until"] = None
            _save_entry(engine, name, entry)
            sys.stdout.write(response)
            if response and not response.endswith("\n"):
                sys.stdout.write("\n")
            print(f"[util-ai-delegate] engine={engine} account={name} seconds={seconds:.1f}")
            return 0
        _save_entry(engine, name, entry)
        if kind == "denied":
            denied.add(engine)
            print(f"{engine}/{name}: 명령 권한이 거절됨(사람 없이 돌려 물을 수 없음) — 이 엔진은 건너뜀. 명령이 필요한 일이면 --engine codex 또는 --full. 로그: {log}", file=sys.stderr)
            if args.account:
                return 1
            continue
        print(f"{engine}/{name} 실행 실패 (종료 코드 {code}). 로그: {log}", file=sys.stderr)
        if args.account or getattr(args, "once", False):
            return 1
    print("모든 계정이 막혔거나 로그인되지 않았습니다.", file=sys.stderr)
    for engine in engines:
        for name, entry in state[engine].items():
            until = _parse_time(entry.get("paused_until"))
            print(f"{engine}/{name}: {until.astimezone().isoformat(timespec='minutes') if until else entry.get('status', 'ok')}", file=sys.stderr)
    return 3


def _accounts(refresh=False):
    state = _state()
    _sync_default_email(state)
    now = datetime.now(timezone.utc)
    engines = ENGINES if refresh is True else (refresh or ())
    fresh = []   # 이번에 실제로 읽은 것만 매니저에 적는다(ISSUE-121)
    if "agy" in engines:  # 안티그래비티는 실행 없이도 `agy usage` 로 남은 %를 알 수 있다
        failed = []
        _update_agy()
        reads = dict(_read_agy_all(list(state["agy"])))
        reads.update(_read_agy_all([n for n, limits in reads.items() if not limits]))   # 못 읽은 것만 한 번 더
        for name, limits in reads.items():
            entry = _state()["agy"].get(name)   # 읽는 동안(계정마다 최대 1분) 다른 실행이 고쳤을 수 있다
            if not limits:
                failed.append(name)
            if limits and entry:
                _apply_limits("agy", entry, limits)
                _agy_day_used(entry, limits["used_percent"])
                _save_entry("agy", name, entry)   # 그 계정 한 줄만(ISSUE-017)
                fresh.append(("agy", entry))
        if failed:   # 조용히 넘어가면 다시 찬 계정이 '다 씀'으로 남아 논다(ISSUE-114)
            print(f"⚠ 안티그래비티 남은 양을 못 읽어 옛 값 그대로인 계정 {len(failed)}개: {', '.join(failed)}")
    if "codex" in engines:
        done, failed = _refresh_codex(list(state["codex"]))
        fresh += [("codex", entry) for entry in done]
        if failed:
            print(f"⚠ 코덱스 남은 양을 못 읽어 옛 값 그대로인 계정 {len(failed)}개: {', '.join(failed)}")
    if engines:
        state = _state()
        print(f"크롬 프로필 매니저 칸 {_sync_many(fresh)}개 맞춤")
    usable = [e for e in state["agy"].values() if e.get("status") != "login"]
    opened = sum(_agy_started_today(e) for e in usable)
    print(f"오늘 안티그래비티: 연 계정 {opened}개 / 하루 몫 {_agy_accounts_per_day(len(usable))}개 (쓸 수 있는 계정 {len(usable)}개)")
    for engine in ENGINES:
        for name, entry in sorted(state[engine].items(), key=lambda item: (item[0] != "default", item[0])):
            until = _is_paused(engine, name, entry, now)
            if until:
                status = f"막힘 ~{until.astimezone().isoformat(timespec='minutes')}까지"
            elif entry.get("status") == "login":
                status = "로그인 안 됨"
            else:
                status = "사용 가능"
            only_pc = (entry.get("only_pc") or "").strip().upper()
            if only_pc:
                status += f" [{only_pc} 전용]"
            used = entry.get("used_percent")
            left = f"남은 {100 - used:.0f}%" if used is not None else "남은 % 모름"
            day = entry.get("day") or {}
            if engine == "agy" and used is not None and day.get("date") == datetime.now().strftime("%Y-%m-%d"):
                left += f" 오늘 {used - day.get('start', used):.0f}%"
            reset = _parse_time(entry.get("resets_at"))
            left += f" (다시 참 {reset.astimezone():%m-%d %H:%M})" if reset else ""
            print(f"{engine:5} {name:10} {entry.get('email', '')[:22]:22} {status:20} {left:28} 마지막 사용: {entry.get('last_used') or '없음'}")


def _login(engine, name, email):
    if not _safe_name(name):
        raise ValueError("계정 이름은 영문·숫자·점·밑줄·하이픈만 쓸 수 있습니다.")
    state = _state()
    if name in state[engine]:
        raise ValueError(f"이미 등록된 계정입니다: {engine}/{name}")
    folder = _account_dir(engine, name)
    folder.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update(_env_values())
    if engine == "codex":
        env["CODEX_HOME"] = str(folder)
        # 기기 코드 로그인은 계정마다 ChatGPT 보안 설정을 켜야 해서, 브라우저 로그인 링크를 그 계정의 크롬 프로필로 연다.
        cmd = [_exe(engine, _env_values()), "login"]
    else:
        _agy_home_env(name, env)
        # 그냥 `agy login` 은 아무 크롬 프로필에나 탭을 연다 → --no-browser 로 링크만 받아 그 계정 프로필에서 열고,
        # 클리커가 읽은 콜백 주소(antigravity.google/oauth-callback?code=…)를 표준 입력으로 넣는다.
        cmd = [_exe(engine, _env_values()), "login", "--no-browser"]
    profile = _chrome_profile_for(email) if email else None
    guest = bool(email and not profile and engine == "codex")
    print(f"{name} 계정 로그인: " + (f"크롬 '{profile}' 에 로그인 창을 엽니다 — '계속'만 누르세요." if profile else
                                   f"게스트 창을 엽니다 — {email} 이메일·비밀번호·메일 코드를 대신 넣습니다(.env 에 없으면 직접)." if guest
                                   else "열린 브라우저에서 로그인하세요(이메일을 주면 그 크롬 프로필로 엽니다)."))
    proc = subprocess.Popen(cmd, env=env, cwd=str(folder),
                            stdin=subprocess.PIPE if engine == "agy" else subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    opened = False
    clicker = None
    for line in proc.stdout:
        clean = re.sub(r"\x1b\[[0-9;]*m", "", line)
        print(clean, end="")
        url = re.search(r"https://\S+", clean)
        if url and profile and not opened and "device" not in url.group(0):
            # 클리커를 먼저 띄워 '지금 있는 창'을 기억하게 한 뒤 연다 — 옛 로그인 창을 누르지 않게(12-12 changsu423)
            clicker = _start_clicker(email, profile, proc)
            _open_in_profile(profile, url.group(0))
            opened = True
        elif url and guest and not opened and "device" not in url.group(0):
            # 녹화해 둔 사람 절차대로 이메일·비밀번호·메일 코드를 넣는다(login_clicker --memo, 12-13)
            clicker = _start_clicker(email, None, proc)
            _open_guest(url.group(0))
            opened = True
    code = proc.wait()
    if clicker and clicker.poll() is None:   # 연 창을 닫고 스스로 끝나게(ISSUE-120) — 바로 죽이면 안 보이게 둔 창이 점으로 남는다
        try:
            clicker.stdin.close()
            clicker.wait(12)
        except (OSError, subprocess.TimeoutExpired):
            clicker.terminate()
    if clicker and clicker.returncode == 2:
        print(f"{email}: 전화번호 확인이 떠서 자동 로그인 불가 — 크롬 프로필 매니저에 '{engine} 안 됨(x)' 표시")
        _mark_unavailable(engine, email)
        state = _state()
        state[engine].pop(name, None)
        _save(state)
        return 2
    state[engine][name] = {"email": email or "", "paused_until": None, "last_used": None,
                           "status": "ok" if code == 0 else "login"}
    _save(state)
    return code


def _chrome_profile_for(email):
    """Chrome 'Local State' 에서 그 이메일로 로그인된 프로필 폴더 이름(예: 'Profile 25')."""
    path = Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "User Data" / "Local State"
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))["profile"]["info_cache"]
    except (OSError, ValueError, KeyError):
        return None
    for folder, info in cache.items():
        if (info.get("user_name") or "").lower() == email.lower():
            return folder
    return None


def _uia_python(vals):
    """클리커를 돌릴 Python — .env UIA_PYTHON, C:\\Python313, 이 PC 에 깔린 Python 중 uiautomation 이 들어 있는 첫 것.
    PC 마다 Python 위치가 달라 C:\\Python313 이 없는 PC 에선 클리커가 조용히 안 떴다(ISSUE-012)."""
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    cands = [_setting("UIA_PYTHON", vals), r"C:\Python313\python.exe",
             *sorted(map(str, local.glob("Programs/Python/Python3*/python.exe")), reverse=True),
             *sorted(map(str, Path("C:/").glob("Python3*/python.exe")), reverse=True)]
    for py in dict.fromkeys(c for c in cands if c):
        if not Path(py).is_file():
            continue
        try:
            ok = subprocess.run([py, "-c", "import uiautomation"], capture_output=True, timeout=30).returncode == 0
        except (OSError, subprocess.SubprocessError):
            ok = False
        if ok:
            return py
    return None


def _start_clicker(email, profile, login_proc):
    """login_clicker.py 를 uiautomation 있는 Python 으로 띄워 '계속'·계정 고르기·비밀번호를 대신 누른다.
    profile 이 None 이면 메모 계정(게스트 창): 이메일·비밀번호·메일 코드까지(--memo).
    전화번호 화면이면 로그인 대기를 끊는다(clicker 종료 코드 2)."""
    vals = _env_values()
    py = _uia_python(vals)
    if not py:
        print("클리커를 못 띄움: uiautomation 이 든 Python 을 이 PC 에서 못 찾음 — 로그인 단추를 사람이 눌러야 함"
              "(`pip install uiautomation` 또는 .env UTIL_AI_DELEGATE__UIA_PYTHON)", flush=True)
        return None
    env = os.environ.copy()
    local = email.split("@")[0].upper().replace(".", "_").replace("-", "_")
    full = re.sub(r"[^A-Z0-9]", "_", email.upper())   # 메모 계정은 아이디가 겹친다(yi2131@hotmail·@nate) → 주소 전체로
    if profile:
        pw = _setting(f"PW_{full}", vals) or _setting(f"PW_{local}", vals) or _setting("GOOGLE_PW", vals)
    else:   # 메모 계정 ChatGPT 비밀번호는 모두 같다 → UTIL_AI_DELEGATE__PW 하나(12-13 교사). 계정별 PW_<키> 는 메일 비밀번호로 쓰인다
        pw = _setting("PW", vals) or _setting(f"PW_{full}", vals)
    if pw:
        env["LOGIN_CLICKER_PASSWORD"] = pw
    env["PYTHONIOENCODING"] = "utf-8"
    where = ["--profile", profile] if profile else ["--memo"]
    clicker = subprocess.Popen([py, str(Path(__file__).with_name("login_clicker.py")), email,
                                *where, "--parent", "--seconds", "240" if profile else "900"],
                               env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               text=True, encoding="utf-8", errors="replace")

    ready_by = time.time() + (30 if profile else 150)   # 메모 계정은 웹메일 준비(교육넷 로그인 등)를 먼저 한다
    for line in clicker.stdout:   # 'READY' = 지금 있는 창을 기억함. 그 뒤에 로그인 창을 연다
        if line.startswith("READY") or time.time() > ready_by:
            break
        print("클리커: " + line, end="", flush=True)

    def watch():
        for line in clicker.stdout:
            if line.startswith("CALLBACK ") and login_proc.stdin:
                print("클리커: 콜백 주소를 agy 에 넣음", flush=True)  # 주소(코드)는 출력하지 않는다
                try:
                    # 뒤이어 '요금제 고르기(Enter plan number)'가 줄바꿈 없이 떠서 줄 단위로는 못 본다 → 1번(무료 Starter)을 미리 넣는다.
                    # 묻지 않으면 남는 줄은 무시된다(12-12 161).
                    login_proc.stdin.write(line[len("CALLBACK "):].strip() + "\n1\n")
                    login_proc.stdin.flush()
                except OSError:
                    pass
            else:
                print("클리커: " + line, end="", flush=True)
        if clicker.wait() != 0 and login_proc.poll() is None:  # 클리커 실패(전화번호·비밀번호 틀림·모르는 화면·시간 끝)
            login_proc.terminate()  # 사람 없이 못 넘기는 화면 — 로그인 대기 끊고 다음 계정으로

    import threading
    threading.Thread(target=watch, daemon=True).start()
    return clicker


def _mark_unavailable(engine, email):
    """크롬 프로필 매니저 공유 설정에 그 계정을 '이 서비스 안 됨'으로(교사가 손으로 x 하던 것)."""
    path = _quota_config_path()
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    service = "antigravity" if engine == "agy" else engine
    entry = config.setdefault("profile_options", {}).setdefault(f"acct:{email}", {})
    services = entry.setdefault("unavailable_services", [])
    if service not in services:
        services.append(service)
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)


def _open_in_profile(profile, url):
    chrome = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google" / "Chrome" / "Application" / "chrome.exe"
    try:
        # 새 창으로: 기존 창의 뒤 탭으로 열리면 클리커가 못 본다(창마다 보이는 탭만 읽힘), 작업자 탭도 안 건드림(12-12)
        subprocess.Popen([str(chrome) if chrome.is_file() else "chrome", f"--profile-directory={profile}", "--new-window", url])
    except OSError as exc:
        print(f"크롬을 열지 못했습니다({exc}). 위 링크를 그 계정 크롬에 붙여 넣으세요.")


def _memo_accounts():
    """크롬 프로필 매니저의 메모 계정(📝, 구글 아닌 ChatGPT 등) {이메일: 'memo:N'}."""
    try:
        memo = json.loads(_quota_config_path().read_text(encoding="utf-8")).get("memo_accounts") or {}
    except (OSError, ValueError):
        return {}
    return {str(v).strip().lower(): k for k, v in memo.items() if isinstance(v, str) and "@" in v}


def _open_guest(url):
    """크롬 게스트 창 — 다른 로그인이 섞이지 않는다(메모 계정: 이메일·비밀번호로 직접 로그인, 12-13)."""
    chrome = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google" / "Chrome" / "Application" / "chrome.exe"
    try:
        subprocess.Popen([str(chrome) if chrome.is_file() else "chrome", "--guest", "--new-window", url])  # 새 창: 클리커가 옛 창과 가른다
    except OSError as exc:
        print(f"크롬을 열지 못했습니다({exc}). 위 링크를 게스트 창에 붙여 넣으세요.")


def _chrome_accounts():
    """(이메일, 프로필 폴더) — Chrome 'Local State' 에서 로그인된 프로필들."""
    path = Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "User Data" / "Local State"
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))["profile"]["info_cache"]
    except (OSError, ValueError, KeyError):
        return []
    return sorted(((info.get("user_name") or "").lower(), folder) for folder, info in cache.items() if info.get("user_name"))


def _unavailable(engine, email, folder):
    """크롬 프로필 매니저에서 교사가 그 서비스에 x 해 둔 계정(profile_options.unavailable_services)."""
    try:
        options = json.loads(_quota_config_path().read_text(encoding="utf-8")).get("profile_options", {})
    except (OSError, ValueError):
        return False
    service = "antigravity" if engine == "agy" else engine
    keys = (f"acct:{email}", f"@Chrome.UserData.{folder.replace(' ', '')}", _memo_accounts().get(email, ""))
    return any(service in (options.get(k) or {}).get("unavailable_services", []) for k in keys)


def _fill_agy_limits(name):
    """새로 등록한 안티그래비티 계정의 남은 %를 읽어 적고 크롬 프로필 매니저 칸도 맞춘다(add·add-all 공통)."""
    limits = _read_agy_limits(name)
    if not limits:
        return
    entry = _state()["agy"][name]
    _apply_limits("agy", entry, limits)
    _save_entry("agy", name, entry)
    _sync_manager("agy", entry)


def _add_all(engine):
    """x 안 된, 아직 등록 안 된 크롬 계정을 하나씩 로그인시키고 짧게 시험해 남은 %를 채운다."""
    if engine == "agy":  # default(지금 로그인된 계정)의 이메일을 채워 같은 계정을 또 등록하지 않게
        state = _state()
        if "default" in state["agy"] and not state["agy"]["default"].get("email"):
            state["agy"]["default"]["email"] = _agy_signed_in_email()
            _save(state)
    # 로그인 실패로 남은 계정(status login)도 다시 한다 — 빼고 새로 등록(12-12: 161·171·172·174 가 계속 건너뛰어짐)
    done = {e.get("email", "").lower() for e in _state()[engine].values() if e.get("status") != "login"}
    todo = [(e, f) for e, f in _chrome_accounts() if e not in done and not _unavailable(engine, e, f)]
    if engine == "codex":   # 메모 계정(구글 아닌 ChatGPT)도 — 게스트 창에서 직접 로그인
        todo += [(e, None) for e in _memo_accounts() if e not in done and not _unavailable(engine, e, "")]
    print(f"{engine}: 새로 등록할 계정 {len(todo)}개 — 창이 뜰 때마다 '계속'만 누르세요.")
    for email, _ in todo:
        state = _state()
        failed = [n for n, e in state[engine].items() if n != "default" and e.get("email", "").lower() == email]
        for n in failed:
            del state[engine][n]
        if failed:
            _save(state)
        name = re.sub(r"[^A-Za-z0-9_.-]", "", email.split("@")[0]) or "acct"
        if name in _state()[engine]:
            name = f"{name}-{len(_state()[engine])}"
        code = _login(engine, name, email)
        if code not in (0, 2):   # 여럿을 잇달아 하면 창이 가려져 못 읽는 일이 있다 — 혼자 다시 하면 됨(12-12 172·174)
            state = _state()
            state[engine].pop(name, None)
            _save(state)
            print(f"{email}: 한 번 더 시도", flush=True)
            code = _login(engine, name, email)
        if code != 0:
            continue
        if engine == "agy":   # 시험 실행은 '오늘 연 계정'으로 세어지고 양도 쓴다 → 남은 %만 읽는다
            _fill_agy_limits(name)
        else:
            main(["run", "--engine", engine, "--account", name, "--timeout", "180", "Reply with exactly: OK"])
    _accounts()
    return 0


def _relogin(engine, names, memo_only):
    """다시 로그인(매달 하던 일, 12-13): 등록 정보는 두고 같은 이름·이메일로 새로 로그인한다.
    메모 계정은 녹화해 둔 절차대로 이메일·비밀번호·메일 코드까지 대신 넣는다."""
    state = _state()
    memo = _memo_accounts()
    picks = [n for n in (names or state[engine]) if n in state[engine] and (names or n != "default")]
    if memo_only:
        picks = [n for n in picks if state[engine][n].get("email", "").lower() in memo]
    missing = [n for n in names if n not in state[engine]]
    if missing:
        raise ValueError(f"등록되지 않은 계정: {', '.join(missing)}")
    print(f"{engine}: 다시 로그인할 계정 {len(picks)}개 — {', '.join(picks) or '없음'}")
    failed = []
    for name in picks:
        state = _state()
        old = state[engine].pop(name)
        _save(state)
        code = _login(engine, name, old.get("email", ""))
        state = _state()
        if code != 0 or name not in state[engine]:
            # 실패하면 계정 폴더의 옛 로그인은 그대로다 — 옛 기록을 통째로 되살린다(status login 으로 두면 쓰지 않게 됨, 12-13)
            state[engine][name] = old
            _save(state)
        else:   # 쉬는 시각·쓴 기록은 그대로 잇는다
            entry = state[engine][name]
            for k in ("paused_until", "held", "last_used", "day", "used_percent", "resets_at", "read_at"):
                if old.get(k) is not None and entry.get(k) is None:
                    entry[k] = old[k]
            _save(state)
        if code != 0:
            failed.append(name)
    print(f"끝 — 실패 {len(failed)}개" + (f": {', '.join(failed)} (relogin {engine} {' '.join(failed)} 로 다시)" if failed else ""))
    return 1 if failed else 0


AGY_WINDOW = timedelta(days=7)
START_WAIT = timedelta(minutes=20)


def _window_open(engine, entry, now=None):
    """이번 사용량 기간이 이미 시작됐나. 두 엔진 모두 첫 대화를 보내는 순간 시작한다(Codex 30일, 안티그래비티 7일).
    안티그래비티는 시작 전이면 '다시 참'이 늘 '지금부터 7일 뒤'로 밀린다(ISSUE-114, 12-23 확인)."""
    now = now or datetime.now(timezone.utc)
    resets = _parse_time(entry.get("resets_at"))
    if not resets or resets <= now:
        return False
    if engine == "agy" and (entry.get("used_percent") or 0) < 1:
        return resets < now + AGY_WINDOW - timedelta(minutes=2)
    return True


def _start_wait_seconds(state, engines, now, limit=START_WAIT):
    """곧(limit 안에) 다시 찰 계정이 있으면 그때까지 남은 초. 지난주와 같은 시각에 돌면 몇 초 차이로 놓친다(ISSUE-114)."""
    left = [(_parse_time(e.get("resets_at")) - now).total_seconds()
            for engine in engines for e in state[engine].values() if _parse_time(e.get("resets_at"))]
    soon = [s for s in left if 0 < s <= limit.total_seconds()]
    return max(soon) + 60 if soon else 0


@contextlib.contextmanager
def _one_start():
    """월요일 예약(둘 다)과 매월 1일 예약(코덱스)이 같은 07:00 에 겹치면 차례로 — 같은 계정에 두 번 보내지 않게(ISSUE-121)."""
    with (Path(data_dir(SKILL)) / "start.lock").open("a+") as lock:
        for _ in range(80 if os.name == "nt" else 0):
            import msvcrt
            try:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(30)
        yield


def _start_logged(engines, dry_run, wait):
    """예약 실행용 — 창 없이 돌므로 결과를 start.log 에 이어 적는다."""
    path = Path(data_dir(SKILL)) / "start.log"
    with _one_start(), path.open("a", encoding="utf-8") as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
        print(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] start {' '.join(engines)}{' (보내지 않음)' if dry_run else ''}")
        try:
            return _start_windows(engines, dry_run, wait)
        except Exception as exc:
            print(f"멈춤: {type(exc).__name__}: {exc}")
            return 1


def _start_windows(engines, dry_run=False, wait=False):
    """다시 찼는데 아직 안 시작한 계정에 한 줄을 보내 기간을 시작시킨다(ISSUE-114). '오늘 연 계정'으로는 안 센다."""
    _accounts(refresh=engines)
    seconds = _start_wait_seconds(_state(), engines, datetime.now(timezone.utc)) if wait else 0
    if seconds:
        print(f"곧 다시 찰 계정이 있어 {seconds / 60:.0f}분 기다림")
        time.sleep(seconds)
        _accounts(refresh=engines)
    state, now, this_pc = _state(), datetime.now(timezone.utc), _this_pc()
    todo, seen = [], set()
    for engine in engines:
        for name, entry in sorted(state[engine].items(), key=lambda item: item[0] == "default"):   # 같은 계정이면 이름 있는 줄로
            email = (entry.get("email") or name).lower()
            if (engine, email) in seen:
                continue
            seen.add((engine, email))
            if entry.get("status") == "login" or (entry.get("only_pc") or this_pc) != this_pc:
                continue
            if not _window_open(engine, entry, now) and not _is_paused(engine, name, entry, now):
                todo.append((engine, name))
    print(f"\n기간을 시작시킬 계정 {len(todo)}개: " + (", ".join(f"{e}/{n}" for e, n in todo) or "없음"))
    if dry_run or not todo:
        return 0
    failed = []
    for engine, name in todo:
        before = _state()[engine][name]
        code = main(["run", "--engine", engine, "--account", name, "--over-daily", "--timeout", "180", "Reply with exactly: OK"])
        entry = _state()[engine][name]
        if engine == "agy":
            entry["last_used"] = before.get("last_used")
            entry["day"] = {"date": datetime.now().strftime("%Y-%m-%d"), "start": entry.get("used_percent") or 0}
            _save_entry(engine, name, entry)
        if code != 0:
            failed.append(f"{engine}/{name}")
    print(f"시작시킴 {len(todo) - len(failed)}개" + (f" · 못 함 {len(failed)}개: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


def _pin_pc(engine, name, email, pc, clear):
    if bool(name) == bool(email):
        raise ValueError("계정 이름 또는 --email 중 하나를 지정하세요.")
    state = _state()
    if engine == "codex":
        _sync_default_email(state)
    if email:
        target = email.strip().lower()
        matches = [n for n, e in state[engine].items() if (e.get("email") or "").strip().lower() == target]
        if not matches:
            raise ValueError(f"이 이메일의 계정이 없습니다: {engine}/{email}")
    else:
        if name not in state[engine]:
            raise ValueError(f"등록되지 않은 계정입니다: {engine}/{name}")
        matches = [name]
    pc_name = (pc or _this_pc()).strip().upper()
    if not clear and not pc_name:
        raise ValueError("PC 이름을 알 수 없습니다. --pc 로 지정하세요.")
    for target_name in matches:
        entry = state[engine][target_name]
        entry["only_pc"] = None if clear else pc_name
        _save_entry(engine, target_name, entry)
        if clear:
            print(f"{engine}/{target_name}: 전용 PC 해제")
        else:
            print(f"{engine}/{target_name}: {pc_name} 전용")
    return 0


def _pause(engine, name, until, hours):
    state = _state()
    if name not in state[engine]:
        raise ValueError(f"등록되지 않은 계정입니다: {engine}/{name}")
    if until:
        parsed = _parse_time(until)
        if not parsed:
            raise ValueError("--until은 ISO 시각이어야 합니다.")
    else:
        parsed = datetime.now(timezone.utc) + timedelta(hours=hours)
    state[engine][name].update(paused_until=parsed.isoformat(timespec="seconds"), held=True)
    _save(state)
    print(f"{engine}/{name}: {parsed.astimezone().isoformat(timespec='minutes')}까지 일시 중지")
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Codex·Antigravity 계정에 긴 작업 맡기기")
    sub = ap.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("prompt", nargs="?")
    run.add_argument("--engine", choices=("auto", *ENGINES), default="auto")
    run.add_argument("--account")
    run.add_argument("--cd", type=Path)
    run.add_argument("--write", action="store_true")
    run.add_argument("--full", action="store_true", help="보호 장치 없이 실행(9222 Chrome·네트워크·PC 명령)")
    run.add_argument("--timeout", type=int, default=1800)
    run.add_argument("--prompt-file")
    run.add_argument("--once", action="store_true", help="실행이 실패하면 다른 계정으로 다시 하지 않음(명령이 두 번 돌면 안 될 때). 사용량·로그인으로 막힌 계정은 그대로 건너뜀")
    run.add_argument("--over-daily", action="store_true", help="안티그래비티 하루 몫(새로 여는 계정 수)을 넘겨도 씀 — 선생님이 괜찮다 한 때만")
    cont = sub.add_parser("continue", help="Codex 앱 대화(기본: 최근 작업반장)에 이어 쓰기 — 사용량 끊기면 --switch 로 앱 계정 바꿔 다시")
    cont.add_argument("--thread", help="대화 id 또는 목록 번호")
    cont.add_argument("--prompt")
    cont.add_argument("--prompt-file")
    cont.add_argument("--switch", action="store_true")
    cont.add_argument("--account")
    cont.add_argument("--timeout", type=int, default=3600)
    cont.add_argument("--dry-run", action="store_true")
    cont.add_argument("--restart-app", action="store_true", help="Codex 앱이 대화를 붙잡고 있으면(active writer) 앱을 끄고 이어 쓴 뒤 다시 켬")
    appacc = sub.add_parser("app-account", help="Codex 앱 로그인 계정 보기·바꾸기(--next)·되돌리기(--restore)")
    appacc.add_argument("name", nargs="?")
    appacc.add_argument("--next", action="store_true")
    appacc.add_argument("--restore", action="store_true")
    acc = sub.add_parser("accounts")
    acc.add_argument("--refresh", action="store_true", help="안티그래비티·코덱스 계정마다 남은 %% 새로 읽기(사용량 안 듦)")
    start = sub.add_parser("start", help="다시 찬 계정에 한 줄을 보내 사용량 기간(Codex 30일·안티그래비티 7일)을 시작시키기")
    start.add_argument("engine", nargs="?", choices=("all", *ENGINES), default="all")
    start.add_argument("--dry-run", action="store_true", help="보내지 않고 누가 해당하는지만")
    start.add_argument("--scheduled", action="store_true", help="예약 실행용: 20분 안에 다시 찰 계정은 기다리고, 결과를 start.log 에 적기")
    add = sub.add_parser("add")
    add.add_argument("engine", choices=ENGINES)
    add.add_argument("name")
    add.add_argument("--email", default="")
    add_all = sub.add_parser("add-all")
    add_all.add_argument("engine", choices=ENGINES)
    relogin = sub.add_parser("relogin", help="등록된 계정 다시 로그인(이름 없으면 default 빼고 전부)")
    relogin.add_argument("engine", choices=ENGINES)
    relogin.add_argument("names", nargs="*")
    relogin.add_argument("--memo", action="store_true", help="메모 계정(구글 아님)만")
    pause = sub.add_parser("pause")
    pause.add_argument("engine", choices=ENGINES)
    pause.add_argument("name")
    group = pause.add_mutually_exclusive_group(required=True)
    group.add_argument("--until")
    group.add_argument("--hours", type=float)
    resume = sub.add_parser("resume")
    resume.add_argument("engine", choices=ENGINES)
    resume.add_argument("name")
    pin = sub.add_parser("pin-pc", help="특정 PC 전용 계정 지정·해제(그 PC 에선 맨 앞, 다른 PC 에선 자동 선택 제외)")
    pin.add_argument("engine", choices=ENGINES)
    pin.add_argument("name", nargs="?")
    pin.add_argument("--email", help="계정 이름 대신 이메일로 줄 찾기(default 포함)")
    pin.add_argument("--pc", help="PC 이름(기본: 이 PC 의 COMPUTERNAME 대문자)")
    pin.add_argument("--clear", action="store_true", help="전용 PC 설정 해제")
    remove = sub.add_parser("remove")
    remove.add_argument("engine", choices=ENGINES)
    remove.add_argument("name")
    args = ap.parse_args(argv)
    try:
        if args.command == "run":
            if not args.prompt and not args.prompt_file:
                raise ValueError('프롬프트 또는 --prompt-file이 필요합니다.')
            if args.timeout < 1:
                raise ValueError("--timeout은 1 이상이어야 합니다.")
            return _run(args)
        if args.command == "continue":
            if not args.prompt and not args.prompt_file:
                raise ValueError("--prompt 또는 --prompt-file 이 필요합니다(예: --prompt 이어서).")
            return _app_continue(args)
        if args.command == "app-account":
            return _app_account(args)
        if args.command == "accounts":
            _accounts(args.refresh)
            return 0
        if args.command == "start":
            engines = list(ENGINES) if args.engine == "all" else [args.engine]
            return _start_logged(engines, args.dry_run, True) if args.scheduled else _start_windows(engines, args.dry_run)
        if args.command == "add":
            code = _login(args.engine, args.name, args.email)
            if code == 0 and args.engine == "agy":   # add-all 처럼 남은 %·매니저 칸까지(12-15 새 프로필 만들기)
                _fill_agy_limits(args.name)
            return code
        if args.command == "add-all":
            return _add_all(args.engine)
        if args.command == "relogin":
            return _relogin(args.engine, args.names, args.memo)
        if args.command == "pause":
            return _pause(args.engine, args.name, args.until, args.hours)
        if args.command == "resume":
            state = _state()
            if args.name not in state[args.engine]:
                raise ValueError(f"등록되지 않은 계정입니다: {args.engine}/{args.name}")
            state[args.engine][args.name].update(paused_until=None, held=False)
            state[args.engine][args.name]["status"] = "ok"
            _save(state)
            print(f"{args.engine}/{args.name}: 다시 사용 가능")
            return 0
        if args.command == "pin-pc":
            return _pin_pc(args.engine, args.name, args.email, args.pc, args.clear)
        if args.command == "remove":
            state = _state()
            if args.name == "default":
                raise ValueError("default 계정을 목록에서 뺄 수 없습니다.")
            if args.name not in state[args.engine]:
                raise ValueError(f"등록되지 않은 계정입니다: {args.engine}/{args.name}")
            del state[args.engine][args.name]
            _save(state)
            print(f"{args.engine}/{args.name}: 목록에서 제거했습니다. 계정 폴더는 남아 있습니다.")
            return 0
    except (OSError, ValueError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
