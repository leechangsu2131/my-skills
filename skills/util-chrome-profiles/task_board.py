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
from datetime import date, datetime, timedelta
from pathlib import Path

TASK_FILES = ("docs/TASKS.md", "TASKS.md", "collab/TASKS.md", "reports/작업관리/TASKS.md")   # 마지막: 옵시디언 보관함
WORKLOG_DIRS = ("docs/worklog/", "collab/logs/", "reports/작업관리/worklog/")
DONE_HEADS = ("완료", "합쳐짐", "병합", "그만둠", "취소", "끝")   # 상태 칸 첫 낱말이 이것이면 끝난 일
ROW = re.compile(r"^\|\s*([A-Z]{1,2}\d+(?:-\d+)?(?:\s+[^|]+)?)\s*\|(.*)\|\s*$")   # T59, P3, U1203-1(투자 작업판)
GDOC = re.compile(r"(?:^gdoc:|docs\.google\.com/document/d/)([\w-]{20,})")
GSHEET = re.compile(r"(?:^gsheet:|docs\.google\.com/spreadsheets/d/)([\w-]{20,})")
GSHEET_RANGES = ("'📋 작업판'!A1:L", "'📦 작업판 보관'!A1:L")
GSHEET_ROW_ID = re.compile(r"^[A-Z]{1,2}\d+(?:-\d+)*$")
_RESULT_DATE_RE = re.compile(r"(?<!\d)(?:(\d{4})-(\d{2})-(\d{2})|(\d{2})-(\d{2}))(?!\d)")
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


GRADE = re.compile(r"^[A-Z]{1,2}(?:\([^)]*\))?\s*·\s*")   # my-skills '등급·상태' 칸: 'P · 열림', 'P(교사 PC) · 대기' → '열림', '대기'
_SEC_P_RE = re.compile(r"\(\s*P\s*(?:\)|,)|교사\s*PC\s*(?:에서만|전용|의\s*Claude\s*Code)|Codex\s*[·,]\s*Antigravity", re.I)
_SEC_R_RE = re.compile(r"\(\s*R\s*(?:\)|,)")
_STATUS_GRADE_RE = re.compile(r"^\s*([RP])(?:\s*\([^)]*\))?\s*·|^\s*([RP])\s*\(")
_PROJECT_P_RE = re.compile(r"^\s*프로젝트\s+P\d+", re.I)
_STATUS_PR_MR_RE = re.compile(r"(?<![A-Z0-9])(PR|MR)\s*([#!])?\s*(\d+(?:\s*[·,]\s*[#!]\s*\d+)*)", re.I)
_SUBJECT_PR_MR_RE = re.compile(r"(?:Merge\s+pull\s+request\s*#|(?<![A-Z0-9])PR\s*[#]?\s*|[(]#)(\d+)\b|\bMR\s*!?\s*(\d+)\b", re.I)
_STATUS_SPLIT_RE = re.compile(r"[(\s]")
_ANY_TID_RE = re.compile(r"(?<![A-Z0-9])([A-Z]{1,2}\d+(?:-\d+)?)(?![0-9]|-\d)", re.I)
_MULTI_SPACE_RE = re.compile(r"\s+")
_OWNER_FULL_RE = re.compile(r"[^\s|]{2,60}")
_WL_BULLET_RE = re.compile(r"^-\s*")
_WL_COLON_RE = re.compile(r"^([^:\s]+)\s*:\s*(.+)$")
_WL_DATE_PREFIX_RE = re.compile(r"^\d{4}-")
_WL_HEAD_SPLIT_RE = re.compile(r"\s+[—-]\s+|\s*\(")
_WL_TID_RE = re.compile(r"\b([A-Z]{1,2}\d+(?:-\d+)?)\b", re.I)
TASK_NAME_RE = re.compile(r"^\s*\*\*([^*\n]{1,20})\*\*\s*[—–-]\s*")


def task_name(text: str) -> str:
    """할 일 칸이 '**이름** —'·'**이름** –'·'**이름** -'으로 시작할 때만 이름을 돌려준다."""
    m = TASK_NAME_RE.match(str(text or ""))
    return m.group(1).strip() if m and m.group(1).strip() else ""


def status_head(status: str) -> str:
    """'막힘(시험지 … 끝남)' → '막힘'. 괄호 안 낱말로 끝났다고 오해하지 않게 첫 낱말만."""
    return _STATUS_SPLIT_RE.split(GRADE.sub("", status.strip()), maxsplit=1)[0]


def is_done(status: str) -> bool:
    return status_head(status).startswith(DONE_HEADS)


def _section_grade(heading: str) -> str:
    """'## D. 교사 PC 에서만 (P)'·'## ★ 큰 프로젝트 — Codex·Antigravity'·'(R)' 절 머리에서 기본 등급을 뽑는다."""
    h = str(heading or "")
    if _SEC_P_RE.search(h):
        return "P"
    if _SEC_R_RE.search(h):
        return "R"
    return ""


def _status_grade(status: str) -> str:
    """상태 칸 머리('R ·'·'P ·'·'P('·'프로젝트 P1')에서 등급을 뽑는다. 없으면 ''."""
    s = str(status or "").strip()
    m = _STATUS_GRADE_RE.match(s)
    if m:
        return (m.group(1) or m.group(2) or "").upper()
    if _PROJECT_P_RE.match(s):
        return "P"
    return ""


def _extract_status_merge_refs(status: str) -> list[tuple[str, int]]:
    """상태 칸의 'PR #286'·'MR !91·!92' 등에서 (PR|MR, 번호) 목록을 뽑는다."""
    out: list[tuple[str, int]] = []
    for m in _STATUS_PR_MR_RE.finditer(str(status or "")):
        kind = m.group(1).upper()
        for num_s in re.findall(r"\d+", m.group(3)):
            pair = (kind, int(num_s))
            if pair not in out:
                out.append(pair)
    return out


def parse_tasks(md: str) -> dict[str, dict]:
    """TASKS.md 표 → {번호: {id, text, files, status, worker, grade}}. 칸이 모자란 줄은 할 일만 채운다.
    머리줄('| 번호 | 할 일 | … | 상태 | 작업자 |')이 있으면 '상태'·'작업자' 칸을 그 자리에서 읽는다(옵시디언 표는 상태 뒤에 작업자 칸)."""
    out: dict[str, dict] = {}
    status_at = worker_at = None
    head_cells = 0   # 머리줄 칸 수(번호 칸 뺌) — 할 일 글 안에 '|' 가 있어 칸이 늘어난 줄은 오른쪽부터 센다
    no_status = False   # 머리줄에 '상태' 칸이 없는 표(투자 '잠긴 일 | 번호 | 이유 |')는 할 일이 아님
    section_grade = ""
    for line in md.splitlines():
        line = line.strip()
        if line.startswith("## "):
            section_grade = _section_grade(line)
            continue
        head = [c.strip() for c in line.strip("|").split("|")] if line.startswith("|") else []
        if head and head[0] in ("번호", "#", "ID", "id"):
            status_at = next((i - 1 for i, c in enumerate(head) if "상태" in c), None)
            worker_at = next((i - 1 for i, c in enumerate(head) if "작업자" in c or "맡은" in c), None)
            no_status = status_at is None
            head_cells = len(head) - 1
            continue
        m = ROW.match(line)
        if not m or no_status:
            continue
        cells = [c.strip() for c in m.group(2).split("|")]
        extra = len(cells) - head_cells if head_cells and len(cells) > head_cells else 0
        if extra:   # 12-18 T116: 글 안의 '|' 로 칸이 밀려 '끝난 기준' 칸을 상태로 읽음 — 늘어난 칸은 앞쪽 글 칸에 생긴 것
            cells = [" | ".join(cells[:extra + 1]), *cells[extra + 1:]]
        status = cells[status_at] if status_at is not None and 0 < status_at < len(cells) else (cells[-1] if len(cells) > 1 else "")
        worker = cells[worker_at] if worker_at is not None and 0 < worker_at < len(cells) else ""
        grade = _status_grade(status) or section_grade
        id_cell = m.group(1).strip()
        id_parts = id_cell.split(None, 1)
        task_id = id_parts[0]
        number_name = id_parts[1].strip() if len(id_parts) > 1 else ""
        task_text = cells[0] if cells else ""
        out[task_id] = {"id": task_id, "text": task_text,
                            "name": number_name if 0 < len(number_name) <= 20 else task_name(task_text),
                            "files": cells[1] if len(cells) > 2 else "", "status": status,
                           "worker": worker.strip("` ").split(" ")[0] if worker else "",
                           "grade": grade}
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


def done_file(tasks_file: str) -> str:
    """작업표 옆의 끝난 일 보관 파일 이름(docs/TASKS.md → docs/TASKS_DONE.md)."""
    return tasks_file.removesuffix("TASKS.md") + "TASKS_DONE.md"


def read_board(repo: Path, fetch: bool = True, days: int = 30) -> dict:
    """저장소 하나의 작업표. {"tasks", "owners", "base", "error"}. 실패해도 예외 없이 error 에 까닭."""
    repo = Path(repo)
    if not (repo / ".git").exists():
        return {"tasks": {}, "owners": {}, "base": "", "error": f"git 저장소가 아님: {repo}"}
    if fetch:
        git(repo, "fetch", "--quiet", "origin", timeout=90)
    base = "origin/main" if git(repo, "rev-parse", "--verify", "--quiet", "origin/main")[0] == 0 else "HEAD"
    md = ""
    tasks_file = ""
    for name in TASK_FILES:
        code, text = git(repo, "show", f"{base}:{name}")
        if code == 0 and text:
            md, tasks_file = text, name
            break
    if not md:
        return {"tasks": {}, "owners": {}, "base": base, "error": "TASKS.md 를 찾지 못함"}
    # 홈페이지는 끝난 줄을 TASKS_DONE.md 로 옮긴다(T183) — 안 읽으면 끝난 일이 '모르는 번호'가 됨. 같은 번호면 TASKS.md 가 지금
    done_md = git(repo, "show", f"{base}:{done_file(tasks_file)}")
    tasks = {**(parse_tasks(done_md[1]) if done_md[0] == 0 else {}), **parse_tasks(md)}
    subjects = git(repo, "log", base, f"--since={days} days ago", "--format=%s")[1].splitlines()
    merge_lines = git(repo, "log", base, "--merges", f"--since={days} days ago", "--format=%cI\t%s")[1].splitlines()
    merges = [{"at": ln.split("\t", 1)[0], "subject": ln.split("\t", 1)[1]} for ln in merge_lines if "\t" in ln]
    logfiles: list[str] = []
    used_dirs: list[str] = []
    for d in WORKLOG_DIRS:
        files = git(repo, "ls-tree", "--name-only", base, d)[1].splitlines()
        if files:
            logfiles += files
            used_dirs.append(d)
    worklog = _read_worklog_lines(repo, base, used_dirs) if used_dirs else []
    done_dates = _read_done_dates(repo, base, tasks_file, days)
    return {"tasks": tasks, "owners": owners_from(tasks, subjects, logfiles), "base": base, "error": "",
            "merges": merges, "worklog": worklog, "done_dates": done_dates}


def gdoc_id(text: str) -> str:
    """그룹 저장소 칸이 구글 문서면 문서 ID: 'gdoc:<ID>' 또는 docs.google.com/document/d/<ID>/… 주소. 아니면 ''."""
    m = GDOC.search((text or "").strip())
    return m.group(1) if m else ""


def gsheet_id(text: str) -> str:
    """그룹 저장소 칸이 구글 시트면 문서 ID: 'gsheet:<ID>' 또는 docs.google.com/spreadsheets/d/<ID>/… 주소. 아니면 ''."""
    m = GSHEET.search((text or "").strip())
    return m.group(1) if m else ""


def google_board(text: str) -> bool:
    """그룹 저장소 칸이 구글 문서나 시트 작업표면 True."""
    return bool(gdoc_id(text) or gsheet_id(text))


def _sheet_cell(row, idx: int | None) -> str:
    if idx is None or idx < 0 or idx >= len(row):
        return ""
    return _MULTI_SPACE_RE.sub(" ", str(row[idx] or "").replace("\r", " ").replace("\n", " ")).strip()


def _find_col(header: list[str], prefix: str) -> int | None:
    return next((i for i, h in enumerate(header) if h.startswith(prefix)), None)


def _last_result_date(text: str, today: date | None = None) -> str:
    """결과 글에서 마지막 유효 날짜(YYYY-MM-DD 또는 MM-DD)를 YYYY-MM-DD 로 뽑는다.
    연도가 있는 미래 날짜는 빼고, 연도가 없는 날짜는 오늘보다 뒤가 되지 않는 가장 가까운 해로 잡는다."""
    ref = today or date.today()
    last = ""
    for m in _RESULT_DATE_RE.finditer(str(text or "")):
        if m.group(1):
            year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if not (1 <= month <= 12 and 1 <= day <= 31):
                continue
            try:
                cand = date(year, month, day)
            except ValueError:
                continue
            if cand > ref:
                continue
        else:
            month, day = int(m.group(4)), int(m.group(5))
            if not (1 <= month <= 12 and 1 <= day <= 31):
                continue
            cand = None
            for y in range(ref.year, ref.year - 5, -1):
                try:
                    d = date(y, month, day)
                except ValueError:
                    continue
                if d <= ref:
                    cand = d
                    break
            if cand is None:
                continue
        last = cand.isoformat()
    return last


def _sanitize_sheet_error(msg, sheet_id: str) -> str:
    s = str(msg or "")
    if sheet_id:
        s = s.replace(sheet_id, "<id>")
    s = re.sub(r"https?://\S+", "<url>", s)
    return s[:80]


def _parse_gsheet_table(rows, today: date | None = None) -> tuple[dict[str, dict], dict[str, str], bool]:
    """시트 탭 하나의 행 목록을 (tasks, done_dates, header_found) 로 바꾼다.
    머리글은 첫 칸이 '번호' 인 줄로 찾고, 칸은 자리 번호가 아니라 앞부분 글자로 찾는다."""
    head_idx = None
    header: list[str] = []
    for i, row in enumerate(rows or []):
        if row and _sheet_cell(row, 0) == "번호":
            head_idx = i
            header = [_sheet_cell(row, j) for j in range(len(row))]
            break
    if head_idx is None:
        return {}, {}, False

    id_col = _find_col(header, "번호")
    text_col = _find_col(header, "할 일")
    files_col = _find_col(header, "건드리는 것")
    status_col = _find_col(header, "상태")
    worker_col = _find_col(header, "작업자")
    result_col = _find_col(header, "결과")
    if result_col is None:   # 📋 탭에는 '결과' 칸이 없다 — 아직 안 옮긴 끝난 일은 메모의 날짜로
        result_col = _find_col(header, "메모")

    tasks: dict[str, dict] = {}
    dates: dict[str, str] = {}
    for row in (rows or [])[head_idx + 1:]:
        if not row:
            continue
        id_cell = _sheet_cell(row, id_col)
        if not id_cell:
            continue
        parts = id_cell.split(None, 1)
        task_id = parts[0]
        if not GSHEET_ROW_ID.fullmatch(task_id):
            continue
        number_name = parts[1].strip() if len(parts) > 1 else ""
        status = _sheet_cell(row, status_col)
        worker_raw = _sheet_cell(row, worker_col)
        tasks[task_id] = {
            "id": task_id,
            "text": _sheet_cell(row, text_col),
            "name": number_name if 0 < len(number_name) <= 20 else "",
            "files": _sheet_cell(row, files_col),
            "status": status,
            "worker": worker_raw.strip("` ").split(" ")[0] if worker_raw else "",
            "grade": _status_grade(status),
        }
        if is_done(status):
            d = _last_result_date(_sheet_cell(row, result_col), today=today)
            if d:
                dates[task_id] = d
    return tasks, dates, True


def read_gsheet_board(sheet_id: str, fetch=None) -> dict:
    """구글 시트 작업표(예: 투자시트의 '📋 작업판'·'📦 작업판 보관')를 서비스 계정으로 읽는다.
    시트를 그 계정에 '뷰어'로 공유해야 한다. 실패해도 예외 없이 error 에 ID·주소 없이 까닭만 적는다."""
    try:
        if fetch is None:
            session, email = _service_account_session()
            r = session.get(
                f"https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}/values:batchGet",
                params=[("ranges", rng) for rng in GSHEET_RANGES],
                timeout=30,
            )
            if r.status_code in (403, 404):
                return {"tasks": {}, "owners": {}, "done_dates": {}, "base": "gsheet",
                        "error": f"구글 시트를 못 읽음 — 시트 공유에 {email} 을 '뷰어'로 넣어 주세요"}
            if r.status_code >= 400:
                return {"tasks": {}, "owners": {}, "done_dates": {}, "base": "gsheet",
                        "error": f"구글 시트 읽기 실패: HTTP {r.status_code}"}
            data = r.json() or {}
            vr = data.get("valueRanges") or []
            tables = [v.get("values") or [] for v in vr[:2]]
        else:
            tables = fetch(sheet_id)
    except Exception as e:
        return {"tasks": {}, "owners": {}, "done_dates": {}, "base": "gsheet",
                "error": f"구글 시트 읽기 실패: {type(e).__name__} {_sanitize_sheet_error(e, sheet_id)}"}

    active_rows = tables[0] if tables and len(tables) >= 1 and tables[0] else []
    archive_rows = tables[1] if tables and len(tables) >= 2 and tables[1] else []
    today = date.today()
    active_tasks, active_dates, active_ok = _parse_gsheet_table(active_rows, today=today)
    if not active_ok:
        return {"tasks": {}, "owners": {}, "done_dates": {}, "base": "gsheet",
                "error": "구글 시트 '📋 작업판'에서 '번호' 머리글을 찾지 못함"}
    archive_tasks, archive_dates, _ = _parse_gsheet_table(archive_rows, today=today)
    tasks = {**archive_tasks, **active_tasks}
    done_dates = {
        tid: d for tid, d in {**archive_dates, **active_dates}.items()
        if tid in tasks and is_done(tasks[tid]["status"])
    }
    return {"tasks": tasks, "owners": owners_from(tasks, [], []), "done_dates": done_dates, "base": "gsheet", "error": ""}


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
    r"""Drive 마크다운 내보내기의 역슬래시 이스케이프를 푼다(칸 안의 \| 는 ¦ 로 바꿔 표가 안 깨지게)."""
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
    head = task.get("name") or re.split(r"[(:(]", text, maxsplit=1)[0].strip()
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


def current_task(board: dict, worker: str, profile_name: str) -> str:
    """그 작업자가 지금 '진행'으로 잡고 있는 일 번호(여럿이면 최근 것). 없으면 ''."""
    return next((t["id"] for t in worker_tasks(board, worker, profile_name, limit=99)
                 if status_head(t.get("status", "")).startswith("진행")), "")


def checklist(board: dict, keys: list[str]) -> list[dict]:
    """맡김표: 항목(시험 id 등)마다 그 이름이 할 일·고칠 파일 칸에 나오는 일.
    flag: 'none' = 맡은 일 없음, 'dup' = 안 끝난 일이 둘 이상, 'done' = 모두 완료, '' = 하나가 진행 중."""
    out = []
    tasks = board.get("tasks") or {}
    for key in keys:
        pat = re.compile(r"(?<![\w-])" + re.escape(key) + r"(?![\w-])")
        hits = [t for t in tasks.values()   # 글자부터 있나 보고 정규식 — 2초마다 일 수백 개를 훑어 느렸다(ISSUE-201)
                if (key in t["text"] and pat.search(t["text"])) or (key in t["files"] and pat.search(t["files"]))]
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


MERGE_SUBJECT = re.compile(
    r"^merge:\s*(?P<branch>\S+)\s*\(\s*(?P<kind>PR|MR)\s*[#!](?P<number>\d+)\s*(?:,\s*(?P<rest>.*))?\)\s*$"
)
MERGE_SECTION = re.compile(r",\s*(?=(?:작성|검토|합침)(?:\s|,|$))")
LOCK_REF = re.compile(r"🔒\s*([A-Z]{1,2}\d+(?:-\d+)?)")
WORKLOG_DATE = re.compile(r"^(?:-\s*)?(\d{4}-\d{2}-\d{2}(?:\s+\d{2}:\d{2})?)\s*(.*)$")
ISO_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})(?:[T\s](\d{2}:\d{2})(?::(\d{2}))?(Z|[+-]\d{2}:?\d{2})?)?")
MD_DAY = re.compile(r"(?<!\d)(\d{1,2})-(\d{1,2})(?!\d)")
ID_TOKEN = re.compile(r"([A-Z]{1,2})(\d+)(?:-(\d+))?")
STATUS_WORKER = re.compile(r"^진행\s*[((]\s*([A-Za-z][\w.-]{1,59})(?=[\s))])")


def parse_merge_subject(text: str) -> dict | None:
    """합침 커밋 제목 'merge: branch (PR #277, 작성 a, b, 검토 c, 합침 d)' 을 읽는다. 꼴이 다르면 None."""
    m = MERGE_SUBJECT.match((text or "").strip())
    if not m:
        return None
    kind, number = m.group("kind"), int(m.group("number"))
    authors: list[str] = []
    reviewer = merger = ""
    rest = (m.group("rest") or "").strip()
    if rest:
        matched_any = False
        for part in MERGE_SECTION.split(rest):
            part = part.strip()
            if part.startswith("작성"):
                matched_any = True
                authors = [a.strip() for a in part[2:].split(",") if a.strip()]
            elif part.startswith("검토"):
                matched_any = True
                reviewer = part[2:].strip().strip(",").strip()
            elif part.startswith("합침"):
                matched_any = True
                merger = part[2:].strip().strip(",").strip()
            else:
                return None
        if not matched_any:
            return None
    mark = "#" if kind == "PR" else "!"
    return {
        "branch": m.group("branch"),
        "kind": kind,
        "number": number,
        "ref": f"{kind} {mark}{number}",
        "authors": authors,
        "reviewer": reviewer,
        "merger": merger,
    }


def lock_refs(text: str) -> list[str]:
    """작업표 줄 글에서 선행 번호('🔒T129')를 중복 없이 처음 순서대로 뽑는다."""
    return list(dict.fromkeys(LOCK_REF.findall(text or "")))


def _read_worklog_lines(repo: Path, base: str, dirs: list[str]) -> list[dict]:
    """WORKLOG_DIRS 안 일지 파일들의 '- ' 줄을 git grep 한 번으로 읽어 [{worker, text, tid}] 로 반환."""
    _, out = git(repo, "grep", "-n", "^- ", base, "--", *dirs)
    entries: list[dict] = []
    for raw in out.splitlines():
        parts = raw.split(":", 3)
        if len(parts) < 4:
            continue
        path, line = parts[1], parts[3].strip()
        fname = Path(path).name
        if fname.upper() == "README.MD":
            continue
        lm = LOGFILE.match(fname)
        worker = lm.group(1) if lm else Path(fname).stem
        tid = lm.group(2) if lm else ""
        entries.append({"worker": worker, "text": line, "tid": tid})
    return entries


def _read_done_dates(repo: Path, base: str, tasks_file: str, days: int) -> dict[str, str]:
    """TASKS.md 최근 diff 에서 완료 상태로 추가된 줄들의 커밋 시각을 뽑는다."""
    if not tasks_file:
        return {}
    _, out = git(repo, "log", base, f"--since={days} days ago", "-p", "-U0", "--format=__COMMIT__%cI", "--", tasks_file)
    dates: dict[str, str] = {}
    cur_at = ""
    for line in out.splitlines():
        if line.startswith("__COMMIT__"):
            cur_at = line[10:].strip()
        elif cur_at and line.startswith("+") and not line.startswith("+++"):
            m = ROW.match(line[1:].strip())
            if m and m.group(1) not in dates:
                cells = [c.strip() for c in m.group(2).split("|")]
                status = cells[-1] if cells else ""
                if is_done(status):
                    dates[m.group(1)] = cur_at
    return dates


def _parse_dt(val, now_dt: datetime | None = None) -> tuple[datetime, bool] | None:
    """날짜/시각 값을 (local naive datetime, has_time) 로 바꾼다. 못 읽으면 None."""
    if isinstance(val, datetime):
        dt = val.astimezone().replace(tzinfo=None) if val.tzinfo else val
        return dt, True
    text = str(val or "").strip()
    if not text:
        return None
    m = ISO_DATE.search(text)
    if m:
        iso = m.group(1)
        if m.group(2):
            tz = (m.group(4) or "").replace("Z", "+00:00")
            if tz and ":" not in tz:
                tz = tz[:3] + ":" + tz[3:]
            sec = m.group(3) or "00"
            dt = datetime.fromisoformat(f"{iso}T{m.group(2)}:{sec}{tz}")
            if dt.tzinfo:
                dt = dt.astimezone().replace(tzinfo=None)
            return dt, True
        return datetime.fromisoformat(iso), False
    if now_dt is not None:
        mm = MD_DAY.search(text)
        if mm:
            month, day = int(mm.group(1)), int(mm.group(2))
            try:
                cand = datetime(now_dt.year, month, day)
                if (cand.date() - now_dt.date()).days > 31:
                    cand = datetime(now_dt.year - 1, month, day)
                return cand, False
            except ValueError:
                return None
    return None


def _within_days(dt_info: tuple[datetime, bool] | None, now_dt: datetime, days: int) -> bool:
    if not dt_info:
        return False
    dt, has_time = dt_info
    if has_time:
        return (now_dt - dt) <= timedelta(days=days)
    return (now_dt.date() - dt.date()).days <= days


def _tid_match(tid: str, text: str) -> bool:
    return bool(re.search(rf"(?<![A-Z0-9]){re.escape(tid)}(?![0-9]|-\d)", text or "", re.I))


def _id_sort_key(tid: str) -> tuple[str, int, int, str]:
    m = ID_TOKEN.fullmatch(tid.upper())
    if m:
        return m.group(1), int(m.group(2)), int(m.group(3) or 0), tid
    return tid, 0, 0, tid


def _explicit_worker(task: dict) -> str:
    m = STATUS_WORKER.match(GRADE.sub("", (task.get("status") or "").strip()))
    if m:
        return m.group(1)
    w = (task.get("worker") or "").strip()
    return w if _OWNER_FULL_RE.fullmatch(w) else ""


def _normalize_merges(merges, now_dt: datetime) -> list[dict]:
    out = []
    for idx, item in enumerate(merges or []):
        if isinstance(item, str):
            at, subj = item.split("\t", 1) if "\t" in item else ("", item)
            parsed = parse_merge_subject(subj)
        elif isinstance(item, dict):
            subj = str(item.get("subject") or "")
            at = item.get("at") or item.get("date") or ""
            parsed = parse_merge_subject(subj) if subj else (
                {k: item[k] for k in ("branch", "kind", "number", "ref", "authors", "reviewer", "merger") if k in item}
                if "kind" in item and "number" in item else None
            )
            if not subj and parsed:
                subj = parsed.get("branch", "")
        else:
            continue
        dt_info = _parse_dt(at, now_dt)
        out.append({"subject": subj, "at": str(at or ""), "dt": dt_info, "parsed": parsed, "idx": idx})
    if out and any(e["dt"] for e in out):
        out.sort(key=lambda e: (e["dt"][0] if e["dt"] else datetime.max, e["idx"]))
    return out


def _normalize_worklog(worklog, now_dt: datetime) -> list[dict]:
    raw_items: list[tuple[str, str, str, str]] = []
    if isinstance(worklog, dict):
        for w, val in worklog.items():
            lines = val.splitlines() if isinstance(val, str) else list(val or [])
            for ln in lines:
                if isinstance(ln, dict):
                    raw_items.append((str(ln.get("worker") or w), str(ln.get("text") or ""), str(ln.get("at") or ""), str(ln.get("tid") or "")))
                else:
                    raw_items.append((str(w), str(ln or ""), "", ""))
    elif isinstance(worklog, list):
        for item in worklog:
            if isinstance(item, dict):
                raw_items.append((str(item.get("worker") or ""), str(item.get("text") or ""), str(item.get("at") or ""), str(item.get("tid") or "")))
            elif isinstance(item, str):
                s = item.strip()
                if s.startswith("- "):
                    raw_items.append(("", s, "", ""))
                else:
                    m = _WL_COLON_RE.match(s)
                    if m and not _WL_DATE_PREFIX_RE.match(m.group(1)):
                        raw_items.append((m.group(1).strip(), m.group(2).strip(), "", ""))
                    else:
                        raw_items.append(("", s, "", ""))
    entries = []
    for idx, (worker, text, at, hint_tid) in enumerate(raw_items):
        clean = " ".join(_WL_BULLET_RE.sub("", text.strip()).split())
        if not clean:
            continue
        dm = WORKLOG_DATE.match(clean)
        at_val = at or (dm.group(1) if dm else "")
        body = dm.group(2).strip() if dm else clean
        head = _WL_HEAD_SPLIT_RE.split(body, maxsplit=1)[0][:48]
        head_ids = [x.upper() for x in _WL_TID_RE.findall(head)]
        if hint_tid and hint_tid.upper() not in head_ids:
            head_ids.append(hint_tid.upper())
        entries.append({
            "worker": worker.strip(),
            "raw": clean[:140],
            "body": body,
            "at": at_val,
            "dt": _parse_dt(at_val, now_dt),
            "head_ids": head_ids,
            "is_quit": "그만둠" in head,
            "idx": idx,
        })
    if entries and any(e["dt"] for e in entries):
        entries.sort(key=lambda e: (e["dt"][0] if e["dt"] else datetime.max, e["idx"]))
    return entries


def task_history(tasks: dict, merges=None, worklog=None, now=None, days: int = 5, chats: dict | None = None) -> dict:
    """저장소 작업표(T 번호 기준) 이력 요약.

    - 안 끝난 일은 번호 순서로 모두, 끝난 일은 끝난 지 days 일 안만 포함하고 나머지는 older_done 으로 센다.
    - 각 줄은 번호·제목·상태·지금 작업자·지나온 작업자(중복 없이 처음 순서)·합침 정보·마지막 소식·locked_by 를 담는다.
    """
    now_info = _parse_dt(now)
    now_dt = now_info[0] if now_info else datetime.now()
    merge_entries = _normalize_merges(merges, now_dt)
    log_entries = _normalize_worklog(worklog, now_dt)
    tasks = tasks or {}
    chats = chats or {}

    merges_by_tid: dict[str, list[dict]] = {}
    for m in merge_entries:
        seen_tids = {t.upper() for t in _ANY_TID_RE.findall(m["subject"])}
        if m["parsed"]:
            seen_tids.update(t.upper() for t in _ANY_TID_RE.findall(m["parsed"].get("branch", "")))
        for tu in seen_tids:
            merges_by_tid.setdefault(tu, []).append(m)

    logs_by_tid: dict[str, list[dict]] = {}
    for e in log_entries:
        if e["head_ids"]:
            for hid in dict.fromkeys(e["head_ids"]):
                logs_by_tid.setdefault(hid, []).append(e)
        else:
            for hid in dict.fromkeys(t.upper() for t in _ANY_TID_RE.findall(e["body"])):
                logs_by_tid.setdefault(hid, []).append(e)

    rows: list[dict] = []
    older_done = 0

    for tid, t in tasks.items():
        status = str(t.get("status") or "")
        done = is_done(status)
        tid_upper = tid.upper()

        if ID_TOKEN.fullmatch(tid_upper):
            tid_merges = merges_by_tid.get(tid_upper, ())
            tid_logs = logs_by_tid.get(tid_upper, ())
        else:
            tid_merges = [m for m in merge_entries if _tid_match(tid, m["subject"]) or
                          (m["parsed"] and _tid_match(tid, m["parsed"].get("branch", "")))]
            tid_logs = [e for e in log_entries if tid_upper in e["head_ids"] or
                        (not e["head_ids"] and _tid_match(tid, e["body"]))]
        parsed_merges = [m for m in tid_merges if m["parsed"]]

        done_dt_info = None
        if done:
            explicit_done = t.get("done_at") or t.get("finished")
            done_dt_info = _parse_dt(explicit_done, now_dt)
            if not done_dt_info:
                for m in reversed(tid_merges):
                    if m["dt"]:
                        done_dt_info = m["dt"]
                        break
            if not done_dt_info:
                for e in reversed(tid_logs):
                    if e["dt"]:
                        done_dt_info = e["dt"]
                        break
            if not done_dt_info:
                done_dt_info = _parse_dt(status, now_dt) or _parse_dt(t.get("text", ""), now_dt)
            if not _within_days(done_dt_info, now_dt, days):
                older_done += 1
                continue

        explicit_w = _explicit_worker(t)
        trail_raw: list[str] = []
        for e in tid_logs:
            if e["worker"]:
                trail_raw.append(e["worker"])
        for m in parsed_merges:
            trail_raw.extend(m["parsed"].get("authors") or [])
        trail_raw.extend(chats.get(tid) or [])
        if explicit_w:
            trail_raw.append(explicit_w)
        trail = list(dict.fromkeys(w for w in trail_raw if w))

        head = status_head(status)
        if explicit_w:
            worker = explicit_w
        elif head in ("열림", "대기"):
            worker = ""
        elif tid_logs:
            worker = "" if tid_logs[-1]["is_quit"] else tid_logs[-1]["worker"]
        elif chats.get(tid):
            worker = chats[tid][-1]
        elif done and parsed_merges and parsed_merges[-1]["parsed"].get("authors"):
            worker = parsed_merges[-1]["parsed"]["authors"][-1]
        else:
            worker = ""

        merge_info = None
        if parsed_merges:
            last_m = parsed_merges[-1]
            merge_info = {**last_m["parsed"], "at": last_m["at"]}
        merge_refs: list[str] = []
        seen_refs: set[tuple[str, int]] = set()

        def _add_ref(kind: str, num: int) -> None:
            pair = (kind.upper(), int(num))
            if pair not in seen_refs:
                seen_refs.add(pair)
                mark = "#" if pair[0] == "PR" else "!"
                merge_refs.append(f"{pair[0]} {mark}{pair[1]}")

        for m_entry in tid_merges:
            if m_entry["parsed"]:
                _add_ref(m_entry["parsed"]["kind"], m_entry["parsed"]["number"])
            else:
                for sm in _SUBJECT_PR_MR_RE.finditer(m_entry["subject"]):
                    if sm.group(1):
                        _add_ref("PR", int(sm.group(1)))
                    elif sm.group(2):
                        _add_ref("MR", int(sm.group(2)))
        for kind, num in _extract_status_merge_refs(status):
            _add_ref(kind, num)

        all_locks = lock_refs(f"{t.get('text', '')} {status}")
        locked_by = [ref for ref in all_locks if ref != tid and not (ref in tasks and is_done(tasks[ref].get("status", "")))]
        grade = str(t.get("grade") or _status_grade(status))

        title = _MULTI_SPACE_RE.sub(" ", str(t.get("text") or "").replace("**", "")).strip()
        rows.append({
            "id": tid,
            "title": title,
            "name": str(t.get("name") or ""),
            "status": status,
            "status_head": head,
            "grade": grade,
            "done": done,
            "done_at": done_dt_info[0].strftime("%Y-%m-%d") if done_dt_info else "",
            "worker": worker,
            "trail": trail,
            "merge": merge_info,
            "merge_refs": merge_refs,
            "last_news": tid_logs[-1]["raw"] if tid_logs else "",
            "locked_by": locked_by,
        })

    rows.sort(key=lambda r: (r["done"], *_id_sort_key(r["id"])))
    return {"rows": rows, "older_done": older_done, "days": days}


if __name__ == "__main__":   # 손으로 확인: python task_board.py <저장소> [항목 …]
    import json
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    b = read_board(Path(sys.argv[1]))
    print(b["error"] or f"{len(b['tasks'])}개 일 ({b['base']})")
    for row in checklist(b, sys.argv[2:]):
        print(json.dumps(row, ensure_ascii=False))
