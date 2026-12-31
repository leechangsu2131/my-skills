#!/usr/bin/env python3
"""작업자끼리 PR 을 서로 검토하고 합치는 도구 (기본 파이썬 + git + gh). 교사 PC 가 없어도 돈다.

    python tools/pr_queue.py                        # 열린 PR 표: 작성자·CI·충돌·검토·다음에 할 일
    python tools/pr_queue.py --name <내 이름>        # 위 표 + 내가 할 일(고칠 것·합칠 것·검토할 것)
    python tools/pr_queue.py --next --name <내 이름>  # 내가 지금 할 일 하나만(claim_task.py --next 가 부름)
    python tools/pr_queue.py --review 260 --name <내 이름>   # 검토 시작: main 과 합쳐 보고 시험·개인정보·카탈로그 점검
    python tools/pr_queue.py --comment 260 --verdict 통과 --text "시험 12개 통과" --name <내 이름>
    python tools/pr_queue.py --merge 260 --name <내 이름>    # 안전 확인을 모두 통과하면 합침(--check 면 확인만)

규칙(자세히는 docs/WORKER_GUIDE.md "서로 검토하고 합치기"):
- 쓴 사람 ≠ 검토·합치는 사람. 검토해서 통과면 검토한 사람이 그 자리에서 합친다(교사 결정 2026-12-17 — 사람 하나로 끝).
- PR 설명에 `합치기: <이름>`(예: 작업반장이 모아 합칠 때)이 있으면 그 사람만 합친다.
- 쉬운 일: 제목 `[쉬운 일]` 또는 설명 첫 줄들에 `쉬운 일` + 작은 변경(한 스킬 폴더·문서, 파일 6개·80줄 안, 시험 assert 안 지움)이면
  쓴 사람이 검토 없이 스스로 합쳐도 된다(CI·충돌·개인정보·규칙 파일 확인은 그대로).
- 검토는 PR 댓글 한 줄로 남긴다: `[검토:<이름>] 통과|고칠 것|교사 결정 — 내용`. 남의 브랜치에는 커밋하지 않는다.
- 검토 뒤 새 커밋이 올라오면 그 검토는 낡은 것 → 다시 검토.
- 이 도구가 합치기를 거절하는 경우(교사 PC·교사 결정으로 넘김): CI 가 아직이거나 실패, main 과 충돌, 검토 없음,
  규칙·도구·CI 설정을 바꾸는 PR, 비밀값·바이너리·큰 PR, task/·fix/·docs/·feature/·refactor/ 가 아닌 브랜치(proj/ 등),
  교사 PC 에서만 하는 일(P), '교사 결정 대기' 일, 🛑 표시,
  개인정보 점검 걸림, 외부 사람이 올린 PR(댓글·PR 모두 저장소 소유자·협업자 것만 센다).
- 하지 않는 것: 강제 푸시, 브랜치 지우기, 남의 브랜치 고치기, 실제 NEIS·발송·결제.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent

VERDICTS = ("통과", "고칠 것", "교사 결정")
REVIEW_RE = re.compile(r"^[ \t]*\[검토:[ \t]*([^\]\s]+)[ \t]*\][ \t]*(통과|고칠 것|교사 결정)[ \t]*(?:[—\-:]+[ \t]*(.*))?$", re.M)
COMMIT_RE = re.compile(r"\(커밋 ([0-9a-f]{7,40})\)")
CLAIM_RE = re.compile(r"^[ \t]*\[검토중:[ \t]*([^\]\s]+)[ \t]*\]", re.M)
AUTHOR_RE = re.compile(r"^[ \t]*(?:작업자|작성자)[ \t]*[:：][ \t]*([^\s,]+)", re.M)
WORKLOG_RE = re.compile(r"^docs/worklog/(.+)\.md$")
NOT_WORKERS = {"README", "orchestrator"}
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}
TEACHER_MARK = "🛑"

CLAIM_MINUTES = 30   # '검토중' 표시가 이 시간 안이면 다른 작업자는 그 PR 을 건너뜀(12-28 표시만 하고 멈춰 2시간 막힘 → 줄임)
EASY_MAX_FILES = 6   # 쉬운 일(쓴 사람이 바로 합침) 상한 — 일지 파일은 세지 않음
EASY_MAX_LINES = 80
EASY_RE = re.compile(r"\[쉬운 일\]|^[ \t]*쉬운 일[ \t]*(?:$|[—–:：-])", re.M)   # '쉬운 일 — …'·'쉬운 일:' 만, '쉬운 일 아님'은 아님
MERGER_RE = re.compile(r"^[ \t]*합치기[ \t]*[:：][ \t]*([^\s,]+)", re.M)
MAX_FILES = 40       # 이보다 큰 PR 은 교사 PC 가 합침
# 작업자끼리 합칠 수 있는 브랜치 이름(WORKER_GUIDE 4: 목록에 없는 일은 feature/·fix/·docs/). proj/(큰 프로젝트)·help/ 등은 교사 PC 가 합침
PEER_BRANCHES = ("task/", "fix/", "docs/", "feature/", "refactor/")

# 합치는 규칙·도구·CI 를 바꾸는 PR 은 작업자끼리 합치지 않는다(스스로 규칙을 바꾸지 못하게)
RULE_FILES = (".github/", ".claude/", "CLAUDE.md", "AGENTS.md", "GEMINI.md", "CONTRIBUTING.md", ".gitignore",
              "docs/WORKER_GUIDE.md", "docs/worker/", "docs/bundles/README.md", "docs/ORCHESTRATION.md", "docs/WORKER_INSTRUCTIONS.md", "WORKER_START.md",
              "tools/claim_task.py", "tools/pr_queue.py", "tools/merge_ready.py", "tools/check_privacy.py",
              "tools/sync_work.py", "tools/start_worker.ps1", "tools/resolve_conflicts.py",
              "tools/build_catalog.py")  # build_catalog 는 CI 와 --review 가 실행함
RULE_NAMES = ("conftest.py", "pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini")  # 어느 폴더에 있든 시험 전체를 건너뛰게 만들 수 있음
RISKY_EXT = (".pdf", ".hwp", ".hwpx", ".xlsx", ".xls", ".xlsm", ".docx", ".doc", ".pptx", ".zip", ".7z", ".sqlite", ".db",
             ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".mp3", ".wav", ".m4a", ".mp4", ".mov")
ENV_FILE = re.compile(r"(^|/)\.env($|\.(?!example$))")
BUNDLE_FILE = re.compile(r"^docs/bundles/(?!readme\.md$)[^/]+\.md$", re.I)   # 묶음 쪽지 — 계획도 검토를 거쳐 작업자끼리 합침
TASKS_ROW = re.compile(r"^[+-]\|\s*[A-Z]\d+\s*\|")


class ApiError(Exception):
    pass


# ───────────────────────── GitHub 접근 (gh api, REST 만) ─────────────────────────

class GhApi:
    def __init__(self, repo: str):
        self.repo = repo

    def _gh(self, args: list[str], timeout: int = 90) -> str:
        try:
            r = subprocess.run(["gh", "api", *args], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=timeout)
        except FileNotFoundError:
            raise ApiError("gh(GitHub CLI)를 못 찾았어요. gh 가 있고 로그인된 곳에서 하세요.")
        except subprocess.TimeoutExpired:
            raise ApiError("GitHub 응답이 너무 늦어요. 잠시 뒤 다시.")
        if r.returncode != 0:
            raise ApiError((r.stderr or r.stdout).strip()[:300] or f"gh 종료값 {r.returncode}")
        return r.stdout

    def get(self, path: str):
        return json.loads(self._gh([f"repos/{self.repo}/{path}"]))

    def list(self, path: str) -> list:
        out, page = [], 1
        sep = "&" if "?" in path else "?"
        while True:
            chunk = self.get(f"{path}{sep}per_page=100&page={page}")
            out += chunk
            if len(chunk) < 100:
                return out
            page += 1

    def _send(self, method: str, path: str, fields: dict) -> dict:
        args = ["-X", method, f"repos/{self.repo}/{path}"]
        for k, v in fields.items():
            args += ["-f", f"{k}={v}"]
        text = self._gh(args)
        return json.loads(text) if text.strip() else {}

    def post(self, path: str, **fields) -> dict:
        return self._send("POST", path, fields)

    def put(self, path: str, **fields) -> dict:
        return self._send("PUT", path, fields)


def run(cmd: list[str], cwd: Path | str | None = None, input: str | None = None, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, input=input, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def detect_repo(cwd: Path | str | None = None) -> str | None:
    env = os.environ.get("PR_QUEUE_REPO")
    if env:
        return env
    url = run(["git", "remote", "get-url", "origin"], cwd=cwd).stdout.strip()
    m = re.search(r"github\.com[:/]+([\w.\-]+/[\w.\-]+?)(?:\.git)?/?$", url)
    return m.group(1) if m else None


def tasks_text(cwd: Path | str | None = None) -> str:
    run(["git", "fetch", "--quiet", "origin", "main"], cwd=cwd)
    names = run(["git", "ls-tree", "--name-only", "origin/main", "docs/bundles/"], cwd=cwd).stdout.splitlines()
    return "\n".join(run(["git", "show", f"origin/main:{n}"], cwd=cwd).stdout   # 묶음 쪽지의 P·결정 대기도 지키게
                     for n in ["docs/TASKS.md", *(n for n in names if BUNDLE_FILE.match(n))])


# ───────────────────────── 모양 ─────────────────────────

@dataclass
class Review:
    reviewer: str
    verdict: str
    text: str
    time: datetime
    commit: str | None = None    # 검토 댓글 끝의 "(커밋 abc1234)" — 그 커밋을 검토했다는 뜻


@dataclass
class Pr:
    number: int
    title: str
    branch: str
    draft: bool
    head_sha: str
    body: str
    files: list[dict]
    authors: set[str]
    mergeable: bool | None
    ci: str                      # success / failure / pending / none
    ci_note: str
    head_time: datetime
    reviews: list[Review] = field(default_factory=list)
    claims: list[tuple[str, datetime]] = field(default_factory=list)
    trusted: bool = True         # 저장소 소유자·협업자가 같은 저장소 브랜치에서 올린 PR
    teacher_flag: bool = False

    @property
    def names(self) -> list[str]:
        return [f["filename"] for f in self.files]


def parse_time(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def parse_reviews(comments: list[dict]) -> tuple[list[Review], list[tuple[str, datetime]]]:
    """저장소 소유자·협업자 댓글에서 `[검토:이름] 판정 — 내용` 과 `[검토중:이름]` 을 읽는다."""
    reviews, claims = [], []
    for c in comments:
        if c.get("author_association") not in TRUSTED:
            continue
        when = parse_time(c["created_at"])
        body = c.get("body") or ""
        for m in REVIEW_RE.finditer(body):
            text = (m.group(3) or "").strip()
            cm = COMMIT_RE.search(text)
            reviews.append(Review(m.group(1), m.group(2), text, when, cm.group(1) if cm else None))
        for m in CLAIM_RE.finditer(body):
            claims.append((m.group(1), when))
    return reviews, claims


def authors_of(files: list[dict], body: str) -> set[str]:
    names = {m.group(1) for f in files if (m := WORKLOG_RE.match(f["filename"]))}
    names |= set(AUTHOR_RE.findall(body or ""))
    return {n for n in names if n not in NOT_WORKERS}


def ci_state(runs: list[dict]) -> tuple[str, str]:
    if not runs:
        return "none", "CI 결과 없음"
    bad = [r for r in runs if r.get("status") == "completed" and r.get("conclusion") not in ("success", "neutral", "skipped")]
    if bad:
        return "failure", ", ".join(f"{r.get('name')}={r.get('conclusion')}" for r in bad[:3])
    waiting = [r for r in runs if r.get("status") != "completed"]
    if waiting:
        return "pending", f"{len(waiting)}/{len(runs)}개 진행 중"
    return "success", f"{len(runs)}개 통과"


def load_pr(api, item: dict, sleep=time.sleep) -> Pr:
    n = item["number"]
    detail = api.get(f"pulls/{n}")
    for _ in range(3):                       # GitHub 가 합칠 수 있는지 계산하는 중이면 잠깐 기다림
        if detail.get("mergeable") is not None:
            break
        sleep(2)
        detail = api.get(f"pulls/{n}")
    files = api.list(f"pulls/{n}/files")
    comments = api.list(f"issues/{n}/comments")
    sha = detail["head"]["sha"]
    runs = api.get(f"commits/{sha}/check-runs?per_page=100").get("check_runs", [])
    commit = api.get(f"commits/{sha}")
    ci, note = ci_state(runs)
    body = detail.get("body") or ""
    head_repo = (detail["head"].get("repo") or {}).get("full_name")
    base_repo = (detail["base"].get("repo") or {}).get("full_name")
    reviews, claims = parse_reviews(comments)
    title = detail.get("title") or ""
    return Pr(
        number=n, title=title, branch=detail["head"]["ref"], draft=bool(detail.get("draft")), head_sha=sha,
        body=body, files=files, authors=authors_of(files, body), mergeable=detail.get("mergeable"),
        ci=ci, ci_note=note, head_time=parse_time(commit["commit"]["committer"]["date"]),
        reviews=reviews, claims=claims,
        trusted=(item.get("author_association", detail.get("author_association")) in TRUSTED and head_repo == base_repo),
        teacher_flag=TEACHER_MARK in title or TEACHER_MARK in "\n".join(body.splitlines()[:6]),
    )


def load_open(api, sleep=time.sleep) -> list[Pr]:
    return [load_pr(api, it, sleep) for it in api.list("pulls?state=open")]


# ───────────────────────── 판단 (순수 함수 — 시험하기 쉽게) ─────────────────────────

def is_author(pr: Pr, name: str | None) -> bool:
    """이름은 대소문자를 가리지 않는다(일지 Codex ↔ --name codex)."""
    return bool(name) and name.casefold() in {a.casefold() for a in pr.authors}


def is_fresh(pr: Pr, r: Review) -> bool:
    """검토가 지금 마지막 커밋에 대한 것인가: 마지막 커밋 뒤에 남겼고, 커밋 번호가 적혀 있으면 그것이 마지막 커밋이어야 한다."""
    return r.time >= pr.head_time and (r.commit is None or pr.head_sha.startswith(r.commit))


def review_state(pr: Pr) -> tuple[str, str]:
    """('teacher'|'changes'|'approved'|'need_review', 설명). 작성자 본인 검토는 세지 않는다."""
    valid = [r for r in pr.reviews if not is_author(pr, r.reviewer)]
    if pr.teacher_flag or any(r.verdict == "교사 결정" for r in valid):
        return "teacher", "교사 결정 표시"
    fresh = [r for r in valid if is_fresh(pr, r)]
    latest: dict[str, Review] = {}
    for r in sorted(fresh, key=lambda r: r.time):
        latest[r.reviewer] = r
    red = [r for r in latest.values() if r.verdict == "고칠 것"]
    if red:
        return "changes", f"{red[0].reviewer}: {red[0].text[:60]}"
    ok = [r for r in latest.values() if r.verdict == "통과"]
    if ok:
        return "approved", ", ".join(sorted(r.reviewer for r in ok))
    older = [r for r in valid if not is_fresh(pr, r)]
    if older:
        return "need_review", "검토 뒤 새 커밋이 올라왔어요 — 다시 검토"
    return "need_review", "검토 없음"


def approvals(pr: Pr) -> list[Review]:
    return [r for r in pr.reviews if r.verdict == "통과" and not is_author(pr, r.reviewer) and is_fresh(pr, r)]


def review_claimed_by(pr: Pr, me: str | None, now: datetime) -> str | None:
    """다른 작업자가 CLAIM_MINUTES 안에 '검토중' 이라고 표시했으면 그 이름."""
    for who, when in sorted(pr.claims, key=lambda c: c[1], reverse=True):
        if who != me and who not in pr.authors and now - when < timedelta(minutes=CLAIM_MINUTES):
            return who
    return None


def task_number(branch: str) -> str | None:
    m = re.match(r"^task/([TS]\d+)(?:-|$)", branch)
    return m.group(1) if m else None


def task_status(tasks: str, number: str) -> str | None:
    m = re.search(r"^\|\s*" + re.escape(number) + r"\s*\|.*\|\s*([^|\n]*?)\s*\|\s*$", tasks, re.M)
    return m.group(1) if m else None


def _row_cells(line: str) -> list[str]:
    return [c.strip() for c in line[1:].strip().strip("|").split("|")]


def _grade(status: str) -> str:
    """'P · 열림' → 'P', '완료(…)' → '' (등급 글자가 없으면 빈 글자)."""
    m = re.match(r"\s*([A-Z])\s*·", status)
    return m.group(1) if m else ""


def tasks_patch_only_status_rows(patch: str) -> bool:
    """TASKS.md 바뀐 줄이 '같은 일의 표 줄에서 마지막 상태 칸만' 바꾼 것인지.
    줄 더하기·지우기, 다른 칸 바꾸기, 등급(P·R) 바꾸기, '결정' 이 걸린 상태 바꾸기는 모두 거절(교사 PC 몫)."""
    changed = [l for l in patch.splitlines() if l[:1] in "+-" and not l.startswith(("+++", "---"))]
    if not (0 < len(changed) <= 24) or not all(TASKS_ROW.match(l) for l in changed):
        return False
    old = [_row_cells(l) for l in changed if l[0] == "-"]
    new = [_row_cells(l) for l in changed if l[0] == "+"]
    if len(old) != len(new):
        return False
    for a, b in zip(old, new):
        if len(a) != len(b) or a[:-1] != b[:-1]:
            return False
        if _grade(a[-1]) == "P" or _grade(b[-1]) not in ("", _grade(a[-1])):
            return False  # P 일은 손대지 않고, 등급은 그대로이거나('R · …') 완료로 빠지는 것만
        if "결정" in a[-1] or "결정" in b[-1]:
            return False
    return True


def bundle_loosened(patch: str) -> bool:
    """묶음 쪽지에서 이미 있던 교사 몫(P 등급·결정 대기)을 풀거나 지웠는지."""
    rows = [(l[0], _row_cells(l)) for l in patch.splitlines() if TASKS_ROW.match(l)]
    new = {c[0]: c[-1] for sign, c in rows if sign == "+"}
    for sign, c in rows:
        if sign != "-":
            continue
        after = new.get(c[0], "")
        if ("결정" in c[-1] and "결정" not in after) or (_grade(c[-1]) == "P" and _grade(after) != "P"):
            return True
    return False


def is_rule_file(name: str) -> bool:
    low = name.lower()
    if low.rsplit("/", 1)[-1] in RULE_NAMES:
        return True
    return any(low == p.lower() or (p.endswith("/") and low.startswith(p.lower())) for p in RULE_FILES)


def path_blockers(files: list[dict]) -> list[str]:
    out = []
    if len(files) > MAX_FILES:
        out.append(f"파일 {len(files)}개 — 큰 PR 은 교사 PC 가 합쳐요")
    for f in files:
        name = f["filename"].replace("\\", "/")
        names = [name] + ([f["previous_filename"].replace("\\", "/")] if f.get("previous_filename") else [])
        low = name.lower()
        for n in names:
            if n.lower() == "docs/tasks.md":
                if n != name or f.get("status") != "modified" or not tasks_patch_only_status_rows(f.get("patch") or ""):
                    out.append("docs/TASKS.md 에서 상태 칸 말고 다른 곳을 바꿈 — 교사 PC 가 합쳐요")
            elif BUNDLE_FILE.match(n):
                if n != name or f.get("status") not in ("added", "modified"):
                    out.append(f"묶음 쪽지({n})를 지우거나 옮김 — 교사 PC 가 합쳐요")
                elif f.get("status") == "modified" and bundle_loosened(f.get("patch") or ""):
                    out.append(f"묶음 쪽지({n})에서 교사 몫(P·결정 대기)을 풂 — 교사 PC 가 합쳐요")
            elif is_rule_file(n):
                out.append(f"규칙·도구·CI 파일({n}) 을 바꿈 — 교사 PC 가 합쳐요")
            if ENV_FILE.search(n):
                out.append(f"비밀값 파일({n})")
        if low.endswith(RISKY_EXT):
            out.append(f"바이너리·문서·이미지 파일({name}) — 눈으로 확인할 사람이 필요해요")
        elif f.get("status") != "removed" and f.get("patch") is None and not (
                f.get("status") == "renamed" and f.get("changes", 0) == 0):
            # 글자 변경(patch)이 없는 것 = 너무 크거나 바이너리. 내용 그대로인 이름 바꾸기만 예외
            out.append(f"내용을 못 봄(큰 변경·바이너리 — {name})")
    return list(dict.fromkeys(out))


def easy_claimed(pr: Pr) -> bool:
    """제목 `[쉬운 일]` 또는 설명 첫 5줄에 `쉬운 일`."""
    return bool(EASY_RE.search(pr.title) or EASY_RE.search("\n".join(pr.body.splitlines()[:5])))


def easy_blockers(pr: Pr) -> list[str]:
    """쉬운 일 조건에서 벗어난 것(비면 쓴 사람이 검토 없이 합쳐도 됨)."""
    why = []
    files = [f for f in pr.files if not WORKLOG_RE.match(f["filename"].replace("\\", "/"))]
    if len(files) > EASY_MAX_FILES:
        why.append(f"파일 {len(files)}개(쉬운 일은 {EASY_MAX_FILES}개 안)")
    lines = sum(int(f.get("changes") or 0) for f in files)
    if lines > EASY_MAX_LINES:
        why.append(f"바뀐 줄 {lines}(쉬운 일은 {EASY_MAX_LINES}줄 안)")
    skills = set()
    for f in files:
        # 이름 바꾸기는 옛 자리도 본다 — 다른 폴더에서 옮겨 오거나 시험 파일을 다른 이름으로 치워 끄는 것(검토 87b380f5)
        names = [f["filename"]] + ([f["previous_filename"]] if f.get("previous_filename") else [])
        for name in (n.replace("\\", "/") for n in names):
            parts = name.split("/")
            if parts[0] == "skills" and len(parts) > 2 and parts[1] == "_shared":
                why.append(f"공용 코드({name}) — 모든 스킬이 씀")
            elif parts[0] == "skills" and len(parts) > 2:
                skills.add(parts[1])
            elif not name.lower().endswith(".md"):
                why.append(f"스킬 폴더 밖 코드({name})")
            if BUNDLE_FILE.match(name) and not tasks_patch_only_status_rows(f.get("patch") or ""):
                why.append(f"묶음 계획({name}) — 쓴 사람 말고 다른 사람이 검토")
        if TEST_FILE_RE.search(f.get("previous_filename") or f["filename"]) and f.get("status") in ("removed", "renamed"):
            why.append(f"시험 파일을 지우거나 이름을 바꿈({f.get('previous_filename') or f['filename']})")
        added_skip = [ln for ln in (f.get("patch") or "").splitlines()
                      if ln.startswith("+") and not ln.startswith("+++") and SKIP_RE.search(ln)]
        if TEST_FILE_RE.search(f["filename"]) and added_skip:
            why.append(f"시험 건너뛰기(skip·xfail)를 더함({f['filename']})")
    if len(skills) > 1:
        why.append(f"스킬 {len(skills)}곳을 고침(쉬운 일은 한 곳)")
    removed, _ = weakened_tests("\n".join(f"+++ b/{f['filename']}\n{f.get('patch') or ''}" for f in files))
    if removed:
        why.append(f"시험 assert {removed}줄을 지움")
    if any(r.verdict == "고칠 것" and not is_author(pr, r.reviewer) for r in pr.reviews):
        why.append("'고칠 것' 검토를 받은 적 있음 — 다시 검토받아 합침")
    return list(dict.fromkeys(why))


def same_name(a: str | None, b: str | None) -> bool:
    return bool(a) and bool(b) and a.casefold() == b.casefold()


def named_merger(pr: Pr) -> str | None:
    m = MERGER_RE.search(pr.body)
    return m.group(1) if m else None


CONFLICT_MSG = "main 과 충돌 — 작성자가 main 을 합쳐 풀어야 해요"


def merge_blockers(pr: Pr, me: str | None, tasks: str, now: datetime) -> list[str]:
    """합칠 수 없는 이유들(비면 합쳐도 됨). me 가 None 이면 '누가 합치든' 기준."""
    why = []
    if not pr.trusted:
        why.append("외부 사람이 올린 PR(또는 다른 저장소 브랜치) — 교사 PC 가 봐요")
    if pr.draft:
        why.append("초안(draft) PR")
    if not pr.branch.startswith(PEER_BRANCHES):
        why.append(f"브랜치 {pr.branch} 는 {'·'.join(PEER_BRANCHES)} 로 시작하지 않음(큰 프로젝트 등) — 교사 PC 가 합쳐요")
    num = task_number(pr.branch)
    status = task_status(tasks, num) if num else None
    if status and re.match(r"\s*P\s*·", status):
        why.append(f"{num} 는 교사 PC 에서만 하는 일(P)")
    if status and "결정 대기" in status:
        why.append(f"{num} 는 '{status}'")
    if pr.mergeable is False:
        why.append(CONFLICT_MSG)
    elif pr.mergeable is None:
        why.append("GitHub 가 아직 합칠 수 있는지 계산 중 — 잠시 뒤")
    if pr.ci == "failure":
        why.append(f"CI 실패({pr.ci_note})")
    elif pr.ci == "pending":
        why.append(f"CI 진행 중({pr.ci_note})")
    elif pr.ci == "none":
        why.append("CI 결과가 아직 없음")
    if not pr.authors:
        why.append("작성자를 알 수 없음(일지 docs/worklog/<이름>.md 가 PR 에 없고 '작업자: <이름>' 줄도 없음)")
    state, info = review_state(pr)
    easy = easy_claimed(pr) and not easy_blockers(pr)
    if state == "teacher":
        why.append("교사 결정이 필요(🛑 또는 검토 댓글)")
    elif state == "changes":
        why.append(f"검토에서 고칠 것이 나옴 — {info}")
    elif state == "need_review" and not (easy and (me is None or is_author(pr, me) or same_name(named_merger(pr), me))):
        why.append(f"통과 검토가 없음({info})")
    why += path_blockers(pr.files)
    if me:
        if is_author(pr, me) and not easy:
            extra = f" — 쉬운 일이 아님: {'; '.join(easy_blockers(pr))}" if easy_claimed(pr) else \
                " — 작은 일이면 PR 제목에 [쉬운 일]"
            why.append("내가 쓴 PR 은 검토한 다른 사람이 합쳐요" + extra)
        boss = named_merger(pr)
        if boss and not same_name(boss, me):
            why.append(f"PR 설명에 '합치기: {boss}' — {boss} 가 모아서 합쳐요(검토만 남기기)")
    return why


def next_step(pr: Pr, tasks: str, now: datetime) -> str:
    if pr.draft:
        return "초안(draft) — 작성자가 끝낸 뒤"
    if pr.mergeable is False:
        return "충돌 — 작성자가 main 을 합쳐 풀기"
    if pr.ci == "failure":
        return f"CI 실패({pr.ci_note}) — 작성자가 고치기"
    state, info = review_state(pr)
    if state == "teacher":
        return "🛑 교사 결정"
    if state == "changes":
        return f"🔴 작성자가 고칠 것 — {info}"
    if state == "need_review" and easy_claimed(pr) and not easy_blockers(pr):
        blockers = merge_blockers(pr, None, tasks, now)
        boss = named_merger(pr)
        if boss and not blockers:
            return f"✅ 쉬운 일 — {boss} 가 모아 합침"
        return "✅ 쉬운 일 — 쓴 사람이 바로 합침" if not blockers else "쉬운 일 · 합치기 전 확인: " + "; ".join(blockers[:2])
    if state == "need_review":
        who = review_claimed_by(pr, None, now)
        return f"👀 {who} 가 검토 중" if who else "👀 검토할 사람 필요" + (f"({info})" if info != "검토 없음" else "")
    blockers = merge_blockers(pr, None, tasks, now)
    boss = named_merger(pr)
    if boss and not blockers:
        return f"✅ 검토 통과({info}) — {boss} 가 모아 합침"
    return "✅ 합칠 수 있음(검토 " + info + ")" if not blockers else "검토 통과 · 합치기 전 확인: " + "; ".join(blockers[:2])


def my_actions(prs: list[Pr], me: str, tasks: str, now: datetime) -> dict[str, list[Pr]]:
    fix, merge, review = [], [], []
    for pr in prs:
        if pr.draft:
            continue
        state, _ = review_state(pr)
        if is_author(pr, me):
            if state == "changes" or pr.mergeable is False or pr.ci == "failure":
                fix.append(pr)
            elif easy_claimed(pr) and not merge_blockers(pr, me, tasks, now):
                merge.append(pr)               # 쉬운 일은 쓴 사람이 바로 합침
            continue
        if state == "approved" and not merge_blockers(pr, me, tasks, now):
            merge.append(pr)
        elif (state == "need_review" and pr.trusted and pr.ci != "failure" and pr.mergeable is not False
              and not (easy_claimed(pr) and not easy_blockers(pr))   # 쉬운 일은 검토가 필요 없음
              and not review_claimed_by(pr, me, now)):
            review.append(pr)
    return {"fix": fix, "merge": merge, "review": review}


def peer_next(prs: list[Pr], me: str, tasks: str, now: datetime) -> tuple[str, Pr] | None:
    """claim_task.py --next 가 쓰는 한 가지: 내 PR 고치기 → 합치기 → 검토하기 (끝난 일을 먼저 마무리)."""
    acts = my_actions(prs, me, tasks, now)
    for kind in ("fix", "merge", "review"):
        if acts[kind]:
            return kind, sorted(acts[kind], key=lambda p: p.number)[0]
    return None


# ───────────────────────── 표 보여 주기 ─────────────────────────

def show_queue(prs: list[Pr], tasks: str, now: datetime, me: str | None) -> None:
    if not prs:
        print("열린 PR 이 없어요.")
    for pr in sorted(prs, key=lambda p: p.number):
        ci = {"success": "✅", "failure": "❌", "pending": "⏳", "none": "—"}[pr.ci]
        conflict = {True: "충돌 없음", False: "⚠ 충돌", None: "충돌 확인 중"}[pr.mergeable]
        who = ", ".join(sorted(pr.authors)) or "?(작성자 모름)"
        print(f"#{pr.number} {pr.branch}{' (초안)' if pr.draft else ''}")
        print(f"     작성자 {who} · CI {ci} {pr.ci_note} · {conflict} · 파일 {len(pr.files)}개")
        print(f"     → {next_step(pr, tasks, now)}")
    if me:
        acts = my_actions(prs, me, tasks, now)
        print(f"\n[{me} 가 할 일]")
        if not any(acts.values()):
            print("  없어요.")
        for pr in acts["fix"]:
            print(f"  🔴 내 PR #{pr.number} 고치기 — {review_state(pr)[1] if review_state(pr)[0] == 'changes' else next_step(pr, tasks, now)}")
        for pr in acts["merge"]:
            print(f"  ✅ 합치기 #{pr.number}: python tools/pr_queue.py --merge {pr.number} --name {me}")
        for pr in acts["review"]:
            print(f"  👀 검토하기 #{pr.number}: python tools/pr_queue.py --review {pr.number} --name {me}")


# ───────────────────────── 검토 (기계 점검) ─────────────────────────

def privacy_check(files: list[dict]) -> tuple[bool, str]:
    """GitHub 가 준 파일별 patch 를 diff 모양으로 이어 check_privacy.py 에 넣는다."""
    parts = []
    for f in files:
        n = f["filename"]
        parts.append(f"diff --git a/{n} b/{n}\n--- a/{n}\n+++ b/{n}\n{f.get('patch') or ''}\n")
    r = run([sys.executable, str(TOOLS / "check_privacy.py"), "--stdin"], input="".join(parts))
    return r.returncode == 0, (r.stdout.strip().splitlines() or [""])[-1]


TEST_FILE_RE = re.compile(r"(^|/)(tests?/|test_[^/]*\.(py|js)$|[^/]*_test\.py$|[^/]*\.test\.js$)")
SKIP_RE = re.compile(r"\bskip\b|\bxfail\b|\.skip\(|\bxit\(|\bxdescribe\(", re.I)


def weakened_tests(diff: str) -> tuple[int, int]:
    """시험 파일에서 지운 assert/expect 줄 수와 더한 줄 수 — 시험을 약하게 바꿨는지 보는 신호."""
    removed = added = 0
    current = ""
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
        elif TEST_FILE_RE.search(current):
            if line.startswith("-") and not line.startswith("---") and re.search(r"\bassert|expect\(|assert\.", line):
                removed += 1
            elif line.startswith("+") and not line.startswith("+++") and re.search(r"\bassert|expect\(|assert\.", line):
                added += 1
    return removed, added


def run_changed_test_files(files: list[str], d: str) -> tuple[bool, str] | None:
    """폴더 전체 시험이 이 PC 에서 main 도 못 돌 때(패키지 없음 등) 바뀐 파이썬 시험 파일만 따로 돌린다. 현재 폴더는 검토용 임시 폴더."""
    prefix = "" if d == "tests" else d + "/"
    rel = [f for f in files if re.search(r"(^|/)test_[^/]*\.py$", f) and (d == "tests" and f.startswith("tests/") or d != "tests" and f.startswith(prefix))
           and Path(f).is_file()]
    if not rel:
        return None
    cwd = "." if d == "tests" else d
    args = [str(Path(f).relative_to(d)) if d != "tests" else f for f in rel]
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args], cwd=cwd, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return r.returncode in (0, 5), (r.stdout.strip().splitlines() or ["(출력 없음)"])[-1]


def review(api, pr: Pr, me: str, tasks: str, now: datetime, repo_dir: Path = ROOT, claim: bool = True,
           force: bool = False) -> int:
    if not pr.trusted:  # --force 로도 넘지 않음: 남의 저장소 코드를 비밀값이 있는 이 PC 에서 돌리지 않는다
        print(f"❌ #{pr.number} 은 외부 사람(또는 다른 저장소 브랜치)이 올린 PR 이라 이 PC 에서 받아 돌리지 않아요 — 교사 PC 가 봐요.")
        return 2
    if is_author(pr, me):
        print(f"❌ #{pr.number} 은 {me} 가 쓴 PR 이라 검토할 수 없어요(쓴 사람 ≠ 검토한 사람).")
        return 2
    other = review_claimed_by(pr, me, now)
    if other and not force:
        print(f"❌ #{pr.number} 은 {other} 가 {CLAIM_MINUTES}분 안에 검토 중이라고 표시했어요. 다른 PR 을 보세요(--next). 그래도 하려면 --force.")
        return 1
    if claim:
        try:
            api.post(f"issues/{pr.number}/comments", body=f"[검토중:{me}] 검토를 시작했어요({now.strftime('%Y-%m-%d %H:%M')} UTC).")
        except ApiError as e:
            print(f"ℹ '검토중' 표시 댓글을 못 올렸어요({e}). 그대로 계속해요.")
    print(f"=== PR #{pr.number} {pr.branch} — 작성자 {', '.join(sorted(pr.authors)) or '?'} ===")
    print(f"제목: {pr.title}")

    results: list[tuple[str, bool | None, str]] = []
    ok, line = privacy_check(pr.files)
    results.append(("개인정보·비밀값 모양", ok, line))
    block = path_blockers(pr.files)
    results.append(("합치기 제한 파일(규칙·바이너리·큰 PR)", not block, "; ".join(block) if block else "없음"))

    tmp = Path(tempfile.mkdtemp(prefix="pr-review-"))
    wt, base = tmp / "wt", tmp / "base"
    old = Path.cwd()
    try:
        run(["git", "fetch", "--quiet", "origin", "main"], cwd=repo_dir)
        if run(["git", "worktree", "add", "--detach", str(wt), "origin/main"], cwd=repo_dir).returncode != 0:
            print("❌ 임시 작업 폴더를 못 만들었어요(git worktree).")
            return 3
        got = run(["git", "fetch", "--quiet", "origin", f"pull/{pr.number}/head"], cwd=wt)
        if got.returncode != 0:
            got = run(["git", "fetch", "--quiet", "origin", pr.branch], cwd=wt)
        if got.returncode != 0:
            print(f"❌ PR 내용을 못 받았어요: {got.stderr.strip()[:200]}")
            return 3
        merged = run(["git", "-c", "user.name=pr-review", "-c", "user.email=pr-review@example.invalid",
                      "merge", "--no-edit", "FETCH_HEAD"], cwd=wt)
        if merged.returncode != 0:
            conflicts = run(["git", "diff", "--name-only", "--diff-filter=U"], cwd=wt).stdout.split()
            results.append(("main 과 합치기", False, "충돌: " + ", ".join(conflicts[:5])))
        else:
            results.append(("main 과 합치기", True, "충돌 없음"))
            files = run(["git", "diff", "--name-only", "origin/main...FETCH_HEAD"], cwd=wt).stdout.split()
            diff = run(["git", "diff", "--no-textconv", "origin/main...FETCH_HEAD"], cwd=wt).stdout
            rem, add = weakened_tests(diff)
            results.append(("시험을 약하게 바꾸지 않았나", not (rem > add), f"시험 파일 assert 줄 지움 {rem} / 더함 {add}"
                            + ("" if rem <= add else " — 약하게 바꾼 건지 읽어 보세요")))
            sys.path.insert(0, str(TOOLS))
            import merge_ready
            os.chdir(wt)
            dirs = merge_ready.test_dirs(files)
            tests = merge_ready.run_tests(dirs) if dirs else []
            failed = {d for d, _, ok_ in tests if not ok_}
            fixed_by_main: dict[str, bool] = {}
            if failed:
                run(["git", "worktree", "add", "--detach", str(base), "origin/main"], cwd=repo_dir)
                os.chdir(base)
                fixed_by_main = {d: ok_ for d, _, ok_ in merge_ready.run_tests(failed)}
                os.chdir(wt)
            for d, msg, ok_ in tests:
                if ok_:
                    results.append((f"시험 {d}", True, msg))
                elif fixed_by_main.get(d) is False:      # main 에서도 실패 = 이 PC 환경 문제일 수 있으니 바뀐 시험 파일만 따로 돌려 본다
                    results.append((f"시험 {d} 전체", None, msg + " — main 에서도 실패(이 PR 탓 아님, 이 PC 패키지 문제일 수 있음)"))
                    extra = run_changed_test_files(files, d)
                    if extra is None:
                        results.append((f"시험 {d}", None, "바뀐 파이썬 시험 파일이 없어 따로 돌리지 못함 — 시험이 돌았다고 믿지 마세요"))
                    else:
                        results.append((f"시험 {d} (바뀐 시험 파일만)", extra[0], extra[1]))
                else:
                    results.append((f"시험 {d}", False, msg + " — main 에서는 통과하는데 이 PR 에서 실패"))
            if not tests:
                results.append(("시험", None, "바뀐 시험 파일이 없어 돌리지 않음(코드를 바꿨다면 시험이 있는지 읽어 보세요)"))
            if (wt / "tools" / "build_catalog.py").is_file():
                cat = run([sys.executable, "tools/build_catalog.py", "--check"], cwd=wt)
                results.append(("카탈로그 점검", cat.returncode == 0, (cat.stdout.strip().splitlines() or [""])[-1]))
    finally:
        os.chdir(old)
        for d in (wt, base):
            if d.exists():
                run(["git", "worktree", "remove", "--force", str(d)], cwd=repo_dir)
        shutil.rmtree(tmp, ignore_errors=True)

    bad = False
    for name, ok_, msg in results:
        mark = "✅" if ok_ else ("ℹ" if ok_ is None else "❌")
        bad |= ok_ is False
        print(f"  {mark} {name}: {msg}")
    print()
    if bad:
        print("기계 점검에서 걸린 게 있어요 → 아래처럼 '고칠 것' 으로 알려 주세요(남의 브랜치는 고치지 않아요).")
        print(f'  python tools/pr_queue.py --comment {pr.number} --verdict "고칠 것" --text "<무엇이 왜 걸렸나>" --name {me}')
    else:
        print("기계 점검은 통과예요. 이제 PR 의 diff 를 직접 읽어 보세요: 범위(TASKS 의 고쳐도 되는 파일), 학생 이름·전화번호, 약해진 시험, 지어낸 사실.")
        print("문제 없으면:")
        print(f'  python tools/pr_queue.py --comment {pr.number} --verdict 통과 --text "<확인한 것: 시험 몇 개, 읽은 범위>" --name {me}')
        print("고칠 것이 있으면 --verdict \"고칠 것\", 교사가 정해야 하면 --verdict \"교사 결정\".")
    return 1 if bad else 0


def comment(api, pr: Pr, me: str, verdict: str, text: str) -> int:
    if verdict not in VERDICTS:
        print(f"❌ --verdict 는 {' / '.join(VERDICTS)} 중 하나예요.")
        return 2
    if is_author(pr, me):
        print(f"❌ #{pr.number} 은 {me} 가 쓴 PR — 자기 PR 에는 검토를 남길 수 없어요.")
        return 2
    if len(text.strip()) < 5:
        print("❌ --text 에 무엇을 확인했는지(또는 무엇을 고칠지) 적어 주세요.")
        return 2
    api.post(f"issues/{pr.number}/comments", body=f"[검토:{me}] {verdict} — {text.strip()} (커밋 {pr.head_sha[:7]})")
    print(f"✅ #{pr.number} 에 검토 댓글을 남겼어요: [검토:{me}] {verdict} (커밋 {pr.head_sha[:7]} 에 대한 검토)")
    return 0


# ───────────────────────── 합치기 ─────────────────────────

def _is_worklog_path(path: str) -> bool:
    return path.startswith("docs/worklog/") and path.endswith(".md")


def _worklog_conflict_check(wt: Path, files: list[str]) -> tuple[list[tuple[str, str, str]], str]:
    """충돌 파일이 모두 docs/worklog/*.md 이고 줄 더하기뿐인지 검사한다."""
    others = [f for f in files if not _is_worklog_path(f)]
    if others:
        return [], f"일지 말고 다른 파일도 충돌함: {', '.join(others)}"
    from resolve_conflicts import is_worklog_append_only
    resolved_inputs: list[tuple[str, str, str]] = []
    for path in files:
        has_base = run(["git", "cat-file", "-e", f":1:{path}"], cwd=wt).returncode == 0
        base = run(["git", "show", f":1:{path}"], cwd=wt).stdout if has_base else None
        ours_r = run(["git", "show", f":2:{path}"], cwd=wt)
        theirs_r = run(["git", "show", f":3:{path}"], cwd=wt)
        if ours_r.returncode != 0 or theirs_r.returncode != 0:
            return [], f"충돌 내용을 못 읽음: {path}"
        if not is_worklog_append_only(base, ours_r.stdout, theirs_r.stdout):
            return [], f"일지 줄을 고치거나 지운 충돌이라 자동으로 풀지 않음: {path}"
        resolved_inputs.append((path, ours_r.stdout, theirs_r.stdout))
    return resolved_inputs, ""


def try_resolve_worklog_conflict(pr: Pr, me: str, repo_dir: Path, check_only: bool = False) -> tuple[str, str]:
    """충돌이 docs/worklog/*.md 줄 더하기뿐이면 임시 worktree 에서 풀고 푸시한다."""
    from resolve_conflicts import merge_worklog
    tmp = Path(tempfile.mkdtemp(prefix="pr-worklog-"))
    wt = tmp / "wt"
    try:
        # 받을 곳까지 적는다 — main 만 받는 복제본(--single-branch·--depth)은 이름만 적으면 origin/<가지> 가 안 생김
        got = run(["git", "fetch", "--quiet", "origin", *(f"+refs/heads/{b}:refs/remotes/origin/{b}" for b in ("main", pr.branch))],
                  cwd=repo_dir)
        if got.returncode != 0:
            return "refused", f"원격 가지(main·{pr.branch})를 못 받음: {got.stderr.strip()[:200]}"
        added = run(["git", "worktree", "add", "--detach", str(wt), f"origin/{pr.branch}"], cwd=repo_dir)
        if added.returncode != 0:
            return "refused", f"임시 작업 폴더를 못 만들었어요: {added.stderr.strip()[:200]}"
        run(["git", "-c", f"user.name={me}", "-c", f"user.email={me}@example.invalid",
             "merge", "--no-commit", "--no-ff", "origin/main"], cwd=wt)
        unmerged = [f for f in run(["git", "diff", "--name-only", "--diff-filter=U"], cwd=wt).stdout.splitlines() if f]
        if not unmerged:
            run(["git", "merge", "--abort"], cwd=wt)
            return "refused", "로컬 병합에서 충돌 파일이 나오지 않음 — GitHub 계산이 늦은 것일 수 있어요"
        inputs, err = _worklog_conflict_check(wt, unmerged)
        if err:
            run(["git", "merge", "--abort"], cwd=wt)
            return "refused", err
        if check_only:
            run(["git", "merge", "--abort"], cwd=wt)
            return "check_ok", ", ".join(unmerged)
        for path, ours, theirs in inputs:
            target = wt / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(merge_worklog(ours, theirs), encoding="utf-8", newline="\n")
            if run(["git", "add", path], cwd=wt).returncode != 0:
                run(["git", "merge", "--abort"], cwd=wt)
                return "refused", f"git add 실패: {path}"
        commit = run(["git", "-c", f"user.name={me}", "-c", f"user.email={me}@example.invalid",
                      "commit", "-m", f"merge: main into {pr.branch} (resolve worklog append-only conflict)"], cwd=wt)
        if commit.returncode != 0:
            return "refused", f"충돌 해결 커밋 실패: {commit.stderr.strip()[:200]}"
        new_sha = run(["git", "rev-parse", "HEAD"], cwd=wt).stdout.strip()
        pushed = run(["git", "push", "origin", f"HEAD:{pr.branch}"], cwd=wt)
        if pushed.returncode != 0:
            return "refused", f"충돌 해결 커밋 푸시 실패: {pushed.stderr.strip()[:200]}"
        return "resolved", new_sha
    finally:
        if wt.exists():
            run(["git", "worktree", "remove", "--force", str(wt)], cwd=repo_dir)
        shutil.rmtree(tmp, ignore_errors=True)


def merge(api, pr: Pr, me: str, tasks: str, now: datetime, check_only: bool = False, repo_dir: Path = ROOT) -> int:
    why = merge_blockers(pr, me, tasks, now)
    ok, line = privacy_check(pr.files)
    if not ok:
        why.append(f"개인정보·비밀값 점검에 걸림({line})")
    authors = ", ".join(sorted(pr.authors))
    reviewers = ", ".join(sorted({r.reviewer for r in approvals(pr)})) or "없음(쉬운 일)"
    other_why = [w for w in why if w != CONFLICT_MSG]
    worklog_resolved_sha = ""
    if CONFLICT_MSG in why and not other_why:
        status, detail = try_resolve_worklog_conflict(pr, me, repo_dir, check_only=check_only)
        if status == "check_ok":
            print(f"✅ #{pr.number} 는 docs/worklog/*.md 줄 더하기 충돌만 있어 자동으로 풀고 합칠 수 있어요(확인만 함): {detail}")
            return 0
        if status == "resolved":
            worklog_resolved_sha = detail
            print(f"ℹ #{pr.number} 의 docs/worklog/*.md 줄 더하기 충돌을 자동으로 풀어 푸시했어요(새 커밋 {worklog_resolved_sha[:7]}).")
            if any(r.reviewer == me for r in approvals(pr)):   # 검토한 사람이 합칠 때만 — 코드는 그대로라 같은 검토를 새 커밋에 이어 적는다
                try:
                    api.post(f"issues/{pr.number}/comments", body=f"[검토:{me}] 통과 — 일지 줄 충돌만 도구가 풀었고 나머지는 "
                             f"검토한 {pr.head_sha[:7]} 에 main 을 합친 것 (커밋 {worklog_resolved_sha[:7]})")
                except ApiError as e:
                    print(f"⚠ 검토를 새 커밋에 이어 적지 못했어요({e}) — 합칠 때 다시 검토해 주세요.")
            try:
                fresh_item = api.get(f"pulls/{pr.number}")
                fresh = load_pr(api, fresh_item)
            except ApiError as e:
                print(f"⚠ 새 커밋 상태를 못 읽어 합치지 않았어요({e}). 자동 검사(CI)가 새 커밋을 기다려야 하면 통과 뒤 다시 --merge 해 주세요.")
                return 1
            if fresh.head_sha != worklog_resolved_sha:   # GitHub 가 아직 앞 커밋의 검사 결과를 준다
                fresh.ci = "pending"
            if fresh.mergeable is False:
                print(f"❌ 새 커밋({worklog_resolved_sha[:7]}) 뒤에도 충돌이 남았어요 — 직접 확인해 주세요.")
                return 1
            if fresh.ci == "failure":
                print(f"❌ 새 커밋({worklog_resolved_sha[:7]})의 자동 검사(CI)가 실패했어요({fresh.ci_note}) — 고친 뒤 다시.")
                return 1
            if fresh.ci in ("pending", "none") or fresh.mergeable is None:
                print(f"⏳ 자동 검사(CI)가 새 커밋({worklog_resolved_sha[:7]})을 기다려야 해요(CI: {fresh.ci}, mergeable: {fresh.mergeable}). "
                      f"통과하면 다시 `python tools/pr_queue.py --merge {pr.number} --name {me}` 로 합쳐 주세요(검토한 사람이 아니면 재검토가 필요함).")
                return 1
            pr = fresh
            why = []
        else:
            why.append(f"자동 해결 안 함 — {detail}")
    if why:
        print(f"❌ #{pr.number} 는 지금 합칠 수 없어요 — 아무것도 바꾸지 않았어요:")
        for w in why:
            print(f"   - {w}")
        return 1
    if check_only:
        print(f"✅ #{pr.number} 는 합칠 수 있어요(확인만 함). 합치려면 --check 를 빼고 다시.")
        return 0
    suffix = " [일지 충돌 자동 해결]" if worklog_resolved_sha else ""
    title = f"merge: {pr.branch} (PR #{pr.number}, 작성 {authors}, 검토 {reviewers}, 합침 {me}){suffix}"
    merge_sha = worklog_resolved_sha or pr.head_sha
    try:
        api.put(f"pulls/{pr.number}/merge", merge_method="merge", sha=merge_sha, commit_title=title)
    except ApiError as e:
        print(f"❌ 합치기가 거절됐어요(그새 새 커밋이 올라왔거나 충돌일 수 있어요): {e}")
        return 1
    print(f"✅ #{pr.number} 를 합쳤어요.")
    print("남은 일(합친 사람이): 그 일(%s)이 TASKS 에서 아직 '열림' 이고 이 PR 로 일 전체가 끝났으면(작성자 일지가 'PR 올림'), "
          "표의 그 줄 상태만 '완료(<날짜> 합침)' 으로 고치는 작은 PR 을 올려요(PR 설명에 `작업자: %s`, 표 줄만 바꾸면 다른 작업자가 합칠 수 있음). "
          "중간 단계('합칠 준비')거나 묶음 쪽지(docs/bundles)의 일이면 그대로 두세요(쪽지 일은 도구가 합친 PR 로 끝난 것을 앎). 합친 기록은 합치기 커밋 제목과 PR 댓글에 남아 일지는 따로 안 써도 돼요. 브랜치는 지우지 않아요(교사 PC 가 정리)."
          % (task_number(pr.branch) or pr.branch, me))
    return 0


# ───────────────────────── 진입점 ─────────────────────────

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", help="내 작업자 이름(일지 파일 이름과 같게)")
    ap.add_argument("--next", action="store_true", help="내가 지금 할 일 하나만")
    ap.add_argument("--review", type=int, metavar="번호", help="그 PR 검토 시작(기계 점검)")
    ap.add_argument("--comment", type=int, metavar="번호", help="그 PR 에 검토 결과 댓글")
    ap.add_argument("--verdict", help="통과 / 고칠 것 / 교사 결정")
    ap.add_argument("--text", default="", help="검토 댓글 내용")
    ap.add_argument("--merge", type=int, metavar="번호", help="그 PR 합치기(안전 확인을 모두 통과하면)")
    ap.add_argument("--check", action="store_true", help="--merge 와 함께: 확인만")
    ap.add_argument("--force", action="store_true", help="--review: 다른 사람의 '검토중' 표시를 무시")
    ap.add_argument("--no-claim", action="store_true", help="--review: '검토중' 댓글을 남기지 않음")
    ap.add_argument("--json", action="store_true", help="표 대신 JSON")
    a = ap.parse_args(argv)

    repo = detect_repo(ROOT)
    if not repo:
        print("❌ GitHub 저장소 주소를 못 알아냈어요(origin 이 github.com 이 아님). 환경변수 PR_QUEUE_REPO=<소유자>/<저장소> 로 알려 주세요.")
        return 2
    api = GhApi(repo)
    now = datetime.now(timezone.utc)
    needs_name = a.next or a.review or a.comment or a.merge
    if needs_name and not a.name:
        print("❌ --name <내 이름> 이 필요해요.")
        return 2
    try:
        tasks = tasks_text(ROOT)
        if a.review or a.comment or a.merge:
            n = a.review or a.comment or a.merge
            item = api.get(f"pulls/{n}")
            if item.get("state") != "open":
                print(f"❌ #{n} 은 열린 PR 이 아니에요.")
                return 1
            pr = load_pr(api, item)
            if a.review:
                return review(api, pr, a.name, tasks, now, claim=not a.no_claim, force=a.force)
            if a.comment:
                return comment(api, pr, a.name, a.verdict or "", a.text)
            return merge(api, pr, a.name, tasks, now, check_only=a.check)
        prs = load_open(api)
    except ApiError as e:
        print(f"❌ GitHub 에서 PR 정보를 못 가져왔어요: {e}")
        return 2
    if a.next:
        pick = peer_next(prs, a.name, tasks, now)
        if not pick:
            print("검토·합치기·고칠 PR 이 없어요.")
            return 1
        kind, pr = pick
        if kind == "fix":
            print(f"다음 일: 내 PR #{pr.number} 고치기 — {next_step(pr, tasks, now)}")
        elif kind == "merge":
            print(f"다음 일: PR #{pr.number} 합치기 — python tools/pr_queue.py --merge {pr.number} --name {a.name}")
        else:
            print(f"다음 일: PR #{pr.number} 검토하기 — python tools/pr_queue.py --review {pr.number} --name {a.name}")
        return 0
    if a.json:
        print(json.dumps([{"number": p.number, "branch": p.branch, "authors": sorted(p.authors), "ci": p.ci,
                           "mergeable": p.mergeable, "review": review_state(p)[0], "next": next_step(p, tasks, now)}
                          for p in prs], ensure_ascii=False, indent=2))
        return 0
    show_queue(prs, tasks, now, a.name)
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
