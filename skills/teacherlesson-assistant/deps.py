"""켤 때 requirements.txt 가운데 없는 부품을 지금 돌고 있는 파이썬에 스스로 깐다 (ISSUE-065).

못 깔아도 수업 비서는 켜진다. requirements.txt 에 적힌 줄만 깔고, 실패하면 6시간 동안은 다시 하지 않는다
(인터넷이 없어 못 깐 것이면 연결되는 대로 다음에 켤 때 바로).
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import pathlib
import re
import site
import socket
import subprocess
import sys
import tempfile
import time

from check_setup import import_name_for, parse_requirement_names

REQUIREMENTS = pathlib.Path(__file__).resolve().parent / "requirements.txt"
LIMIT_S = 180.0              # 까는 데 모두 합쳐 쓰는 시간
RETRY_AFTER_S = 6 * 3600     # 실패한 뒤 다시 해 보기까지
NO_PIP = "LESSON_ASSISTANT_NO_PIP"
PIP = ["-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--retries", "1", "--timeout", "15"]
BROKEN = {   # 부품(소문자) → 없으면 안 되는 것
    "requests": "진도 불러오기·저장이",
    "truststore": "진도 서버 연결이",
    "pymupdf": "지도서 PDF 읽기(단원 개관·수업 준비)가",
    "qrcode": "휴대폰 사진이",
    "pillow": "신고할 때 화면 갈무리가",
    "psutil": "옛 수업 비서 끄기·열려 있는 창 다시 쓰기가",
    "gspread": "일정·할 일 칸이",
    "imageio-ffmpeg": "녹음을 MP3 로 받기·하루 녹음이",
}


def _name(line: str) -> str:
    return parse_requirement_names(line)[0]


def missing(requirements: pathlib.Path = REQUIREMENTS, find_spec=importlib.util.find_spec) -> list[str]:
    """import 할 수 없는 것의 요구 줄 그대로."""
    out = []
    for raw in pathlib.Path(requirements).read_text(encoding="utf-8-sig").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not parse_requirement_names(line):
            continue
        try:
            found = find_spec(import_name_for(_name(line))) is not None
        except (ImportError, ValueError):
            found = False
        if not found:
            out.append(line)
    return out


def _run(args: list[str], timeout: float) -> tuple[int | None, str]:
    """(끝난 번호, 출력). 시간이 넘으면 그 프로세스만 끄고 번호는 None. 출력은 파일로 받아 끈 뒤에 안 매달린다."""
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        try:
            code = proc.wait(timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            code = None
        log.seek(0)
        return code, log.read().decode("utf-8", "replace")


def mask(text: str) -> str:
    """주소에 든 계정·비밀번호를 가린다(사설 색인·프록시)."""
    return re.sub(r"(?<=://)[^/\s]*@", "***@", text)


def _python() -> str:
    return f"{sys.executable} {sys.version_info[0]}.{sys.version_info[1]}"


def _online() -> bool:
    try:
        socket.create_connection(("pypi.org", 443), 3).close()
        return True
    except OSError:
        return False


def _failed_lately(record: pathlib.Path, lines: list[str], now: float, online) -> bool:
    try:
        old = json.loads(record.read_text(encoding="utf-8"))
        lately = (old["python"] == _python() and set(lines) <= set(old["missing"])
                  and 0 <= now - old["failed_at"] < RETRY_AFTER_S)
        return lately and not (old.get("online") is False and online())   # 그때 인터넷이 없었고 지금은 되면 바로 다시
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _use_new_site() -> None:
    """사용자 site 폴더가 이번 설치로 처음 생겼으면 지금 파이썬도 보게 한다."""
    if site.ENABLE_USER_SITE:
        user = site.getusersitepackages()
        if os.path.isdir(user) and user not in sys.path:
            site.addsitedir(user)
    importlib.invalidate_caches()


def _install(lines: list[str], run, clock) -> str:
    """한 번에 깔고, 실패하면 하나씩. 모두 합쳐 LIMIT_S 초. 돌려주는 것은 pip 출력."""
    end, logs = clock() + LIMIT_S, []

    def pip(some: list[str]) -> bool:
        left = end - clock()
        if left <= 0:
            return False
        try:
            code, text = run([sys.executable, *PIP, *some], left)
        except OSError as exc:
            code, text = 1, f"{type(exc).__name__}: {exc}"
        logs.append(f"$ pip install {' '.join(some)}\n{text}\n" + ("(시간 넘김)\n" if code is None else f"(끝 {code})\n"))
        return code == 0

    if not pip(lines) and len(lines) > 1:
        for line in lines:
            pip([line])
    return "".join(logs)


def ensure(data, requirements: pathlib.Path = REQUIREMENTS, run=_run, find_spec=importlib.util.find_spec,
           clock=time.monotonic, now=time.time, online=_online) -> list[str]:
    """없는 부품을 깐다. 끝내 못 깐 요구 줄을 돌려준다. 어떤 일이 있어도 예외를 내지 않는다."""
    try:
        lines = missing(requirements, find_spec)
        if not lines:
            return []
        data = pathlib.Path(data)
        record = data / "deps.json"
        if not os.environ.get(NO_PIP) == "1" and not _failed_lately(record, lines, now(), online):
            print(f"부품을 까는 중이에요(처음 한 번, 1~2분): {', '.join(map(_name, lines))}", flush=True)
            log = _install(lines, run, clock)
            _use_new_site()
            lines = missing(requirements, find_spec)
            try:
                data.mkdir(parents=True, exist_ok=True)
                (data / "deps.log").write_text(mask(log)[-8000:], encoding="utf-8")
                if lines:
                    record.write_text(json.dumps({"python": _python(), "missing": lines, "failed_at": now(), "online": online()}), encoding="utf-8")
                else:
                    record.unlink(missing_ok=True)
            except OSError:
                pass
        for line in lines:
            name = _name(line)
            what = BROKEN.get(name.lower(), "일부 기능이")
            print(f"못 깐 부품: {name} — {what} 안 될 수 있어요", flush=True)
        if lines:
            print("인터넷이 되면 다음에 켤 때 다시 깔아 봐요(인터넷이 되는데도 못 깔았으면 6시간 뒤부터)", flush=True)
        return lines
    except Exception as exc:  # noqa: BLE001  (부품 때문에 수업 비서가 안 켜지면 안 된다)
        print(f"부품 확인을 건너뛰어요: {type(exc).__name__}", flush=True)
        return []
