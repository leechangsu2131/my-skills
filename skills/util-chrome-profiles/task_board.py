"""저장소 작업표 읽기 (ISSUE-046): 그룹에 연결한 git 저장소의 TASKS.md·커밋 제목·일지 파일로
'어느 작업자가 어떤 번호(T59)를 맡았는지'와 '맡김표(시험 id 등) 항목마다 누가 맡았는지'를 알아낸다.

- 읽기만 한다(git fetch 말고는 저장소를 바꾸지 않음). 대화 내용은 읽지 않는다 — 요약하지 않고 저장소 기록만 비춘다.
- 작업표 모양(HomePage `docs/TASKS.md`): `| T59 | 할 일 | 고칠 파일 | 끝난 기준 | 상태 |`, 상태는 `진행(이름 …)`·`선생님`·`완료` 등.
- 맡은 사람: 상태 칸 `진행(claude-web-163 …)` > 커밋 제목 맨 앞 `[claude-web-163] T59 …` (제목 뒤쪽에 나오는 다른 번호는
  소유로 치지 않음 — 'T54 … 목록 연결은 T53 합친 뒤') > 일지 파일 `docs/worklog/claude-web-163-T59.md`.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

TASK_FILES = ("docs/TASKS.md", "TASKS.md", "collab/TASKS.md", "reports/작업관리/TASKS.md")   # 마지막: 옵시디언 보관함
WORKLOG_DIRS = ("docs/worklog/", "collab/logs/", "reports/작업관리/worklog/")
DONE_HEADS = ("완료", "합쳐짐", "병합", "그만둠", "취소", "끝")   # 상태 칸 첫 낱말이 이것이면 끝난 일
ROW = re.compile(r"^\|\s*([A-Z]{1,2}\d+(?:-\d+)?)\s*\|(.*)\|\s*$")   # T59, P3, U1203-1(투자 작업판)
GDOC = re.compile(r"(?:^gdoc:|docs\.google\.com/document/d/)([\w-]{20,})")
MD_ESCAPE = re.compile(r"\\([\\_\[\]!~&*#`>+=.(){}-])")
TAG = re.compile(r"^\[([^\]\s]{2,60})\]\s*(.*)$")
LEAD_IDS = re.compile(r"[A-Z]{1,2}\d+(?:\s*[·,/]\s*[A-Z]{1,2}\d+)*")
CODE = re.compile(r"`([^`]{2,80})`")
LOGFILE = re.compile(r"^(.+?)-([A-Z]{1,2}\d+)\.md$")


def git(repo: Path, *args: str, timeout: int = 60) -> tuple[int, str]:
    try:
        p = subprocess.run(["git", "-c", "core.quotepath=false", "-C", str(repo), *args], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return p.returncode, p.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


GRADE = re.compile(r"^[A-Z]{1,2}\s*·\s*")   # my-skills '등급·상태' 칸: 'P · 열림' → '열림'


def status_head(status: str) -> str:
    """'막힘(시험지 … 끝남)' → '막힘'. 괄호 안 낱말로 끝났다고 오해하지 않게 첫 낱말만."""
    return re.split(r"[(\s(]", GRADE.sub("", status.strip()), maxsplit=1)[0]


def is_done(status: str) -> bool:
    return status_head(status).startswith(DONE_HEADS)


def parse_tasks(md: str) -> dict[str, dict]:
    """TASKS.md 표 → {번호: {id, text, files, status, worker}}. 칸이 모자란 줄은 할 일만 채운다.
    머리줄('| 번호 | 할 일 | … | 상태 | 작업자 |')이 있으면 '상태'·'작업자' 칸을 그 자리에서 읽는다(옵시디언 표는 상태 뒤에 작업자 칸)."""
    out: dict[str, dict] = {}
    status_at = worker_at = None
    no_status = False   # 머리줄에 '상태' 칸이 없는 표(투자 '잠긴 일 | 번호 | 이유 |')는 할 일이 아님
    for line in md.splitlines():
        line = line.strip()
        head = [c.strip() for c in line.strip("|").split("|")] if line.startswith("|") else []
        if head and head[0] in ("번호", "#", "ID", "id"):
            status_at = next((i - 1 for i, c in enumerate(head) if "상태" in c), None)
            worker_at = next((i - 1 for i, c in enumerate(head) if "작업자" in c or "맡은" in c), None)
            no_status = status_at is None
            continue
        m = ROW.match(line)
        if not m or no_status:
            continue
        cells = [c.strip() for c in m.group(2).split("|")]
        status = cells[status_at] if status_at is not None and 0 < status_at < len(cells) else (cells[-1] if len(cells) > 1 else "")
        worker = cells[worker_at] if worker_at is not None and 0 < worker_at < len(cells) else ""
        out[m.group(1)] = {"id": m.group(1), "text": cells[0] if cells else "",
                           "files": cells[1] if len(cells) > 2 else "", "status": status,
                           "worker": worker.strip("` ").split(" ")[0] if worker else ""}
    return out


def lead_ids(subject: str) -> list[str]:
    """커밋 제목(태그 뒤)에서 맨 앞에 나오는 번호 묶음만: 'T55·T56 등록' → [T55, T56], 'T54 … T53' → [T54]."""
    m = LEAD_IDS.search(subject)
    return re.findall(r"[A-Z]{1,2}\d+", m.group(0)) if m else []


def owners_from(tasks: dict, subjects: list[str], logfiles: list[str]) -> dict[str, list[str]]:
    """번호 → 맡은 작업자들(앞일수록 확실·최근). subjects 는 최근 것부터."""
    owners: dict[str, list[str]] = {}

    def add(tid: str, who: str) -> None:
        if tid in tasks and who and who not in owners.setdefault(tid, []):
            owners[tid].append(who)

    for tid, t in tasks.items():   # 상태 칸 '진행(claude-web-163 12-03 05:08)' — 괄호 안 첫 낱말
        m = re.match(r"^진행\s*[((]\s*([A-Za-z][\w.-]{1,59})(?=[\s))])", GRADE.sub("", t["status"].strip()))   # '진행 (1차: …)' 은 이름 아님
        if m:
            add(tid, m.group(1))
    for tid, t in tasks.items():   # '작업자' 칸(옵시디언 표)
        if re.fullmatch(r"[^\s|]{2,60}", t.get("worker") or ""):
            add(tid, t["worker"])
    for s in subjects:
        m = TAG.match(s.strip())
        if m:
            for tid in lead_ids(m.group(2)):
                add(tid, m.group(1))
    for f in logfiles:
        m = LOGFILE.match(Path(f).name)
        if m:
            add(m.group(2), m.group(1))
    return owners


def read_board(repo: Path, fetch: bool = True, days: int = 30) -> dict:
    """저장소 하나의 작업표. {"tasks", "owners", "base", "error"}. 실패해도 예외 없이 error 에 까닭."""
    repo = Path(repo)
    if not (repo / ".git").exists():
        return {"tasks": {}, "owners": {}, "base": "", "error": f"git 저장소가 아님: {repo}"}
    if fetch:
        git(repo, "fetch", "--quiet", "origin", timeout=90)
    base = "origin/main" if git(repo, "rev-parse", "--verify", "--quiet", "origin/main")[0] == 0 else "HEAD"
    md = ""
    for name in TASK_FILES:
        code, text = git(repo, "show", f"{base}:{name}")
        if code == 0 and text:
            md = text
            break
    if not md:
        return {"tasks": {}, "owners": {}, "base": base, "error": "TASKS.md 를 찾지 못함"}
    tasks = parse_tasks(md)
    subjects = git(repo, "log", base, f"--since={days} days ago", "--format=%s")[1].splitlines()
    logfiles: list[str] = []
    for d in WORKLOG_DIRS:
        logfiles += git(repo, "ls-tree", "--name-only", base, d)[1].splitlines()
    return {"tasks": tasks, "owners": owners_from(tasks, subjects, logfiles), "base": base, "error": ""}


def gdoc_id(text: str) -> str:
    """그룹 저장소 칸이 구글 문서면 문서 ID: 'gdoc:<ID>' 또는 docs.google.com/document/d/<ID>/… 주소. 아니면 ''."""
    m = GDOC.search((text or "").strip())
    return m.group(1) if m else ""


def _service_account_session():
    """중앙 .env 의 서비스 계정(GOOGLE_SERVICE_ACCOUNT_FILE 또는 GOOGLE_CREDENTIALS_JSON)으로 Drive 읽기 전용 세션."""
    import json
    import os
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession
    scopes = ["https://www.googleapis.com/auth/drive.readonly"]
    path = os.path.expandvars(os.environ.get("GOOGLE_SERVICE_ACCOUNT_FILE", "").strip().strip('"'))
    if path and Path(path).is_file():
        creds = service_account.Credentials.from_service_account_file(path, scopes=scopes)
    elif os.environ.get("GOOGLE_CREDENTIALS_JSON", "").strip().startswith("{"):
        creds = service_account.Credentials.from_service_account_info(json.loads(os.environ["GOOGLE_CREDENTIALS_JSON"]), scopes=scopes)
    else:
        raise RuntimeError("중앙 .env 에 서비스 계정(GOOGLE_SERVICE_ACCOUNT_FILE)이 없음")
    return AuthorizedSession(creds), creds.service_account_email


def gdoc_markdown(text: str) -> str:
    """Drive 마크다운 내보내기의 역슬래시 이스케이프를 푼다(칸 안의 \| 는 ¦ 로 바꿔 표가 안 깨지게)."""
    return MD_ESCAPE.sub(r"\1", text.replace("\\|", "¦"))


def read_gdoc_board(doc_id: str, export=None) -> dict:
    """구글 문서 작업표(예: 투자 TASKS_작업판)를 서비스 계정으로 읽는다. 문서를 그 계정에 '뷰어'로 공유해야 한다.
    읽은 글은 메모리에만(저장 안 함). 커밋·일지가 없으니 주인은 상태 칸 '진행(이름)'·'작업자' 칸으로만."""
    try:
        if export is None:
            session, email = _service_account_session()
            r = session.get(f"https://www.googleapis.com/drive/v3/files/{doc_id}/export",
                            params={"mimeType": "text/markdown"}, timeout=30)
            if r.status_code == 404:
                return {"tasks": {}, "owners": {}, "base": "gdoc",
                        "error": f"구글 문서를 못 읽음 — 문서 공유에 {email} 을 '뷰어'로 넣어 주세요"}
            r.raise_for_status()
            md = r.content.decode("utf-8", "replace")
        else:
            md = export(doc_id)
    except Exception as e:   # 라이브러리·네트워크·권한 — 매니저는 멈추지 않고 까닭만 보인다
        return {"tasks": {}, "owners": {}, "base": "gdoc", "error": f"구글 문서 읽기 실패: {type(e).__name__} {str(e)[:80]}"}
    tasks = parse_tasks(gdoc_markdown(md))
    if not tasks:
        return {"tasks": {}, "owners": {}, "base": "gdoc", "error": "구글 문서에서 '| 번호 | … |' 작업표를 찾지 못함"}
    return {"tasks": tasks, "owners": owners_from(tasks, [], []), "base": "gdoc", "error": ""}


def task_label(task: dict) -> str:
    """카드에 쓸 짧은 이름: 'T59 수행평가 시험지 올리기 math-3-2-6-perf · 진행'.
    할 일 앞부분(괄호·쌍점 앞, 18자) + 시험 id 처럼 생긴 백틱 이름(낱말-숫자, 파일·경로 아님)."""
    text = task.get("text", "")
    head = re.split(r"[(:(]", text, maxsplit=1)[0].strip()
    head = head if len(head) <= 18 else head[:17] + "…"
    code = next((c for c in CODE.findall(text)
                 if "/" not in c and "." not in c and re.search(r"[a-z]-\d", c)), "")
    return " ".join(p for p in (task["id"], head, code) if p) + f" · {status_head(task.get('status', '')) or '?'}"


def same_worker(owner: str, worker: str, profile_name: str) -> bool:
    """작업자 이름이 같거나(claude-web-163), 이름을 모르면 프로필 이름으로 끝나는 작업자(…-163)."""
    if worker:
        return owner == worker
    return bool(profile_name) and owner.endswith("-" + profile_name)


def worker_tasks(board: dict, worker: str, profile_name: str, limit: int = 2) -> list[dict]:
    """그 작업자가 맨 앞 주인인, 아직 안 끝난 일(번호 큰 것 = 최근 먼저)."""
    rows = []
    for tid, owners in (board.get("owners") or {}).items():
        t = board["tasks"].get(tid)
        if t and owners and same_worker(owners[0], worker, profile_name) and not is_done(t["status"]):
            rows.append(t)
    rows.sort(key=lambda t: int(re.sub(r"\D", "", t["id"]) or 0), reverse=True)
    return rows[:limit]


def checklist(board: dict, keys: list[str]) -> list[dict]:
    """맡김표: 항목(시험 id 등)마다 그 이름이 할 일·고칠 파일 칸에 나오는 일.
    flag: 'none' = 맡은 일 없음, 'dup' = 안 끝난 일이 둘 이상, 'done' = 모두 완료, '' = 하나가 진행 중."""
    out = []
    tasks = board.get("tasks") or {}
    for key in keys:
        pat = re.compile(r"(?<![\w-])" + re.escape(key) + r"(?![\w-])")
        hits = [t for t in tasks.values() if pat.search(t["text"]) or pat.search(t["files"])]
        rows = [{"id": t["id"], "status": status_head(t["status"]), "done": is_done(t["status"]),
                 "owner": ((board.get("owners") or {}).get(t["id"]) or [""])[0]} for t in hits]
        open_rows = [r for r in rows if not r["done"]]
        flag = "none" if not rows else "dup" if len(open_rows) > 1 else "done" if not open_rows else ""
        out.append({"key": key, "tasks": rows, "flag": flag})
    return out


def short_owner(owner: str) -> str:
    """'claude-web-163' → '163'(현황판 카드 이름과 맞춤)."""
    m = re.match(r"^claude-web-(.+)$", owner)
    return m.group(1) if m else owner


if __name__ == "__main__":   # 손으로 확인: python task_board.py <저장소> [항목 …]
    import json
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    b = read_board(Path(sys.argv[1]))
    print(b["error"] or f"{len(b['tasks'])}개 일 ({b['base']})")
    for row in checklist(b, sys.argv[2:]):
        print(json.dumps(row, ensure_ascii=False))
