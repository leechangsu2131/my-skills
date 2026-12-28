# -*- coding: utf-8 -*-
"""비즈코더(경북교육청 웍스 AI 계정) 여러 개를 나눠 쓰기 (ISSUE-116).

  python bizcoder.py status                     계정마다 로그인·남은 기간
  python bizcoder.py run <계정> [bizcoder run 인자 ...]   예: run lee2131 "이 글을 고쳐 줘"
  python bizcoder.py login <계정> <크롬 폴더>     30일마다 다시 로그인(단추는 저절로 누름). 예: login lee2131 Default
크롬 폴더의 웍스 AI(https://gov.wrks.ai/ko)에 먼저 로그인돼 있어야 한다. 지금: lee2131=Default, tlsgks124="Profile 1", silver120="Profile 4"
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "_shared"))
from skill_env import data_dir  # noqa: E402

ROOT = Path(data_dir("util-ai-delegate")) / "accounts" / "bizcoder"
CHROME = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google/Chrome/Application/chrome.exe"
URL = re.compile(r"https://gov\.bizcoder\.ai/api/cli/oauth/authorize\S+")


def env_for(name: str) -> dict[str, str]:
    return {**os.environ, "XDG_DATA_HOME": str(ROOT / name / "share"), "XDG_STATE_HOME": str(ROOT / name / "state")}


def exe() -> str:
    path = shutil.which("bizcoder")
    if not path:
        raise SystemExit("bizcoder 명령이 없습니다.")
    return path


def whoami(name: str) -> str:
    out = subprocess.run([exe(), "whoami"], env=env_for(name), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return " · ".join(line.strip() for line in out.stdout.splitlines()[:3] if line.strip())


def profile_label(folder: str) -> str:
    """창 오른쪽 위 프로필 단추 이름 — 'chalres (창수)' 또는 '창수'."""
    path = Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/User Data/Local State"
    info = json.loads(path.read_text(encoding="utf-8"))["profile"]["info_cache"][folder]
    given, name = info.get("gaia_given_name") or "", info.get("name") or ""
    return name if info.get("is_using_default_name") or not given or given == name else f"{given} ({name})"


def login(name: str, folder: str) -> int:
    label = profile_label(folder)
    (ROOT / name).mkdir(parents=True, exist_ok=True)
    log = ROOT / name / "login.log"
    with log.open("w", encoding="utf-8") as out:
        proc = subprocess.Popen([exe(), "login", "--gov"], env=env_for(name), stdin=subprocess.DEVNULL, stdout=out, stderr=out)
    try:
        url = None
        for _ in range(20):
            time.sleep(1)
            url = URL.search(log.read_text(encoding="utf-8", errors="replace"))
            if url:
                break
        if not url:
            print("로그인 주소가 나오지 않았습니다.")
            return 1
        state = re.search(r"state=([^&\s]+)", url.group())
        subprocess.Popen([str(CHROME), f"--profile-directory={folder}", "--new-window", url.group()])
        said = ""
        for _ in range(14):
            time.sleep(2)
            done = proc.poll() is not None   # 끝났으면 한 번만 더 불러 남은 창을 닫는다
            said = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "bizcoder_press.ps1"),
                                   "-Profile", label, "-State", state.group(1) if state else "-"],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()
            if said:
                print(said)
            if done:
                break
        if proc.poll() != 0:
            print("끝나지 않았습니다." + (" 그 크롬 프로필의 웍스 AI 에 먼저 로그인하세요: https://gov.wrks.ai/ko" if "NEED" in said else ""))
            return 1
    finally:
        if proc.poll() is None:   # 이 함수가 띄운 bizcoder 만(npm 껍데기 아래 자식까지)
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    print(f"{name}: {whoami(name)}")
    return 0


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if argv[:1] == ["status"]:
        for path in sorted(p for p in ROOT.glob("*") if p.is_dir()):
            print(f"{path.name}: {whoami(path.name)}")
        return 0
    if argv[:1] == ["login"] and len(argv) == 3:
        return login(argv[1], argv[2])
    if argv[:1] == ["run"] and len(argv) >= 3:
        if not (ROOT / argv[1]).is_dir():
            print(f"없는 계정입니다: {argv[1]}")
            return 1
        below = 0x00004000 if os.name == "nt" else 0   # 작업자는 한 단계 뒤(ISSUE-252)
        return subprocess.run([exe(), "run", *argv[2:]], env=env_for(argv[1]), creationflags=below).returncode
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
