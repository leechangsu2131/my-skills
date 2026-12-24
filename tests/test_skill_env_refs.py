"""중앙 .env 의 ${이름} 가리키기 — python-dotenv·대신 쓰는 읽기·Node 가 같은 값을 내는지."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SHARED = Path(__file__).resolve().parents[1] / "skills" / "_shared"
sys.path.insert(0, str(SHARED))
import skill_env  # noqa: E402

TEXT = """# 계정 모음
NAVER_2_ID=someone
NAVER_2_PW=a$b!%c&d
OLD_PW=${NAVER_2_PW}
MAIL="${NAVER_2_ID}@naver.com"
PLAIN=pa$$word$1
MISSING=[${NO_SUCH_KEY_XYZ}]
"""
WANT = {"NAVER_2_ID": "someone", "NAVER_2_PW": "a$b!%c&d", "OLD_PW": "a$b!%c&d", "MAIL": "someone@naver.com",
        "PLAIN": "pa$$word$1", "MISSING": "[]"}


@pytest.fixture
def envfile(tmp_path):
    p = tmp_path / ".env"
    p.write_text(TEXT, encoding="utf-8", newline="\r\n")
    return p


def test_with_dotenv(envfile):
    pytest.importorskip("dotenv")
    assert skill_env._parse(envfile) == WANT


def test_without_dotenv(envfile, monkeypatch):
    monkeypatch.setitem(sys.modules, "dotenv", None)
    assert skill_env._parse(envfile) == WANT


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_node(envfile):
    code = "const e=require(process.argv[1]);console.log(JSON.stringify(e.parse(require('fs').readFileSync(process.argv[2],'utf8'))))"
    r = subprocess.run(["node", "-e", code, str(SHARED / "skill_env.js"), str(envfile)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == WANT
