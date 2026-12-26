# -*- coding: utf-8 -*-
"""전주교대 팩트챗(BAZE) 게이트웨이로 Claude Code 쓰기 (ISSUE-115). 키는 중앙 .env 의 jeonju_api.

  python jnue.py check           키가 되는지, 남은 크레딧, 쓸 수 있는 클로드 모델
  python jnue.py run [인자 ...]   그 키로 Claude Code 열기(평소 Claude Code 로그인은 그대로)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_shared"))
from skill_env import env_values  # noqa: E402

NAME = "jeonju_api"
BASE = "https://factchat-cloud.mindlogic.ai/v1/gateway"
SITE = "https://jnue.factchat.bot/dashboard"


def key() -> str:
    value = (env_values("util-ai-delegate").get(NAME) or "").strip()
    if not value:
        raise SystemExit(f"키가 없습니다. {SITE} → 왼쪽 아래 API Gateway → API 키 생성 → 복사 → 중앙 .env 에 {NAME}=키")
    return value


def get(path: str, token: str):
    req = urllib.request.Request(BASE + path, headers={"Authorization": f"Bearer {token}", "User-Agent": "my-skills"})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return res.status, json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")[:300]


def check() -> int:
    token = key()
    code, models = get("/claude/v1/models/", token)
    if code != 200:
        print(f"안 됩니다({code}): {models}")
        return 1
    rows = models.get("data", models) if isinstance(models, dict) else models
    print("클로드 모델:", ", ".join(str(r.get("id", r)) if isinstance(r, dict) else str(r) for r in rows))
    code, credit = get("/credits/", token)
    print(f"크레딧({code}):", json.dumps(credit, ensure_ascii=False)[:600])
    return 0


def run(args: list[str]) -> int:
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY" and not k.startswith("CLAUDE_CODE_")}
    env.pop("CLAUDECODE", None)
    env.update(ANTHROPIC_BASE_URL=BASE + "/claude", ANTHROPIC_AUTH_TOKEN=key())
    exe = shutil.which("claude")
    if not exe:
        print("claude 명령을 찾지 못했습니다.")
        return 1
    below = 0x00004000 if os.name == "nt" else 0   # 작업자는 한 단계 뒤(ISSUE-252)
    return subprocess.run([exe, *args], env=env, creationflags=below).returncode


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    command = argv[0] if argv else ""
    if command == "run":
        return run(argv[1:])
    if command == "check":
        return check()
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
