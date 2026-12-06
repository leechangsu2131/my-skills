"""군영 ↔ 크롬(·엣지) 프로필: 프로필 목록을 읽고, 정해진 주소만 그 프로필로 연다.

- 프로필 목록: 브라우저의 `User Data/Local State` (util-chrome-profiles 와 같은 방식, 그 코드는 창 화면에 묶여 있어 따로 둠)
- 그룹·마지막 Claude 대화: 크롬 프로필 매니저의 공유 설정(config.json)을 **읽기만** 한다
- 열기: `<exe> --profile-directory=<폴더> <주소>` — 주소는 claude.ai·chatgpt.com·gemini 만
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

LOCAL = Path(os.environ.get("LOCALAPPDATA", ""))
BROWSERS = [
    {"prefix": "", "label": "Chrome", "exe": "chrome.exe", "install": Path("Google") / "Chrome", "env": "CHROME_USER_DATA_DIR"},
    {"prefix": "edge:", "label": "Edge", "exe": "msedge.exe", "install": Path("Microsoft") / "Edge", "env": "EDGE_USER_DATA_DIR"},
]
ALLOWED = ("https://claude.ai/", "https://chatgpt.com/", "https://gemini.google.com/")


def _exe(b: dict) -> str | None:
    for base in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        p = Path(os.environ.get(base, "")) / b["install"] / "Application" / b["exe"]
        if p.exists():
            return str(p)
    return None


def _short(name: str, email: str) -> str:
    """매니저와 같은 짧은 이름: 262a168@… → 168, 그 밖에는 프로필 이름."""
    local = (email or "").split("@")[0]
    m = re.match(r"^[0-9]*[a-zA-Z]+(\d+)$", local)
    if m:
        return m.group(1)
    return (name or local or "?").strip()[:16]


def profiles() -> dict[str, dict]:
    """{sid: {sid, name, email, folder, exe, browser}} — sid 는 매니저 설정과 같은 "acct:이메일"(엣지는 "edge:acct:…")."""
    out = {}
    for b in BROWSERS:
        exe = _exe(b)
        ud = Path(os.path.expandvars(os.environ.get(b["env"], "")) or LOCAL / b["install"] / "User Data")
        state = ud / "Local State"
        if not exe or not state.is_file():
            continue
        try:
            cache = json.loads(state.read_text(encoding="utf-8"))["profile"]["info_cache"]
        except (OSError, ValueError, KeyError):
            continue
        for folder, info in cache.items():
            email = (info.get("user_name") or "").strip()
            sid = f"{b['prefix']}acct:{email.lower()}" if email else b["prefix"] + folder
            out[sid] = {"sid": sid, "name": (b["label"] + " " if b["prefix"] else "") + _short(info.get("name") or folder, email),
                        "email": email, "folder": folder, "exe": exe, "browser": b["label"]}
    return out


def manager_config() -> dict:
    """크롬 프로필 매니저의 공유 설정(읽기만). 찾지 못하면 빈 dict."""
    try:
        mgr = str(Path(__file__).resolve().parents[2] / "util-chrome-profiles")
        if mgr not in sys.path:
            sys.path.insert(0, mgr)
        from config_path import shared_data_dir  # 순수 함수(파일을 만들거나 합치지 않음)
        p = shared_data_dir(data_dir("util-chrome-profiles", create=False)) / "config.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except Exception:
        return {}


def info() -> dict:
    """화면에 줄 것: 프로필(sid·짧은 이름·브라우저), 매니저 그룹별 순서, 프로필별 마지막 Claude 대화 주소.
    sid 가 매니저와 같은 "acct:이메일" 이라 이메일은 이 PC 의 화면·저장(save.json)에 들어간다(저장소에는 안 올라감)."""
    pr, cfg = profiles(), manager_config()
    groups = {g.get("name", ""): [s for s in g.get("profiles", []) if s in pr] for g in cfg.get("groups", []) if isinstance(g, dict)}
    last = {}
    for sid, url in (cfg.get("last_chat_urls") or {}).items():
        if sid in pr and isinstance(url, str) and url.startswith("https://claude.ai/"):
            last[sid] = url
    return {"profiles": [{k: v[k] for k in ("sid", "name", "browser")} for v in pr.values()], "groups": groups, "lastClaude": last}


def open_url(sid: str, url: str) -> tuple[bool, str]:
    # 공백·따옴표·제어문자(탭·줄바꿈 등)가 있으면 거절해 인자 끼워 넣기를 막는다
    if not any(url.startswith(a) for a in ALLOWED) or any(c in '" ' or ord(c) < 32 or ord(c) == 127 for c in url):
        return False, "열 수 없는 주소입니다"
    p = profiles().get(sid)
    if not p:
        return False, "그 프로필을 찾지 못했습니다"
    subprocess.Popen([p["exe"], f"--profile-directory={p['folder']}", url])  # 목록으로 넘겨 셸을 거치지 않음
    return True, p["name"]


def dashboard_sid(open_sids: set[str] | None = None) -> str | None:
    """매니저 현황판이 뜨는 프로필과 같은 규칙: 작업 상태 '🚫 제외'(claude_excluded) 계정 — 창이 열린 것 먼저, 그다음 매니저 그룹 순서.
    Claude 일 창에 띄우면 매니저의 탭 앞에 두기·20초 읽기와 엉키므로 Claude 를 안 쓰는 계정을 쓴다(util-chrome-profiles dashboard_profile)."""
    cfg, pr = manager_config(), profiles()
    excluded = [s for s in cfg.get("claude_excluded", []) if s in pr]
    order = [s for g in cfg.get("groups", []) if isinstance(g, dict) for s in g.get("profiles", [])]
    excluded.sort(key=lambda s: order.index(s) if s in order else len(order))
    return next((s for s in excluded if open_sids and s in open_sids), excluded[0] if excluded else None)


def open_camp(url: str, open_sids: set[str] | None = None) -> tuple[bool, str]:
    """군영 화면을 현황판과 같은 프로필의 새 탭으로. 이 PC 의 군영 주소만 연다."""
    if not re.fullmatch(r"http://127\.0\.0\.1:\d{4,5}/app/index\.html", url):
        return False, "군영 주소가 아닙니다"
    sid = dashboard_sid(open_sids)
    p = sid and profiles().get(sid)
    if not p:
        return False, "현황판 프로필('🚫 제외' 계정)을 찾지 못했습니다"
    subprocess.Popen([p["exe"], f"--profile-directory={p['folder']}", url])
    return True, p["name"]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    d = info()
    print(len(d["profiles"]), "profiles;", {k: len(v) for k, v in d["groups"].items()}, "; lastClaude", len(d["lastClaude"]))
