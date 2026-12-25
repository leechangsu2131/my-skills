"""크롬 프로필 네 그룹(홈페이지·투자·옵시디언·깃허브) 점검 숫자를 한 번에 센다 (읽기만, 저장소·시트를 고치지 않음).

    python tools/group_review.py              지금 숫자를 표로
    python tools/group_review.py --save       + 기록 파일에 오늘 줄을 덧붙임(같은 날 다시 돌리면 그날 줄을 바꿈)
    python tools/group_review.py --history    쌓인 줄 보기

세는 것
- 할 일: 그룹 작업판의 줄을 끝남 / 닫기 기다림(일은 끝났는데 확인·정리가 안 돼 남음) / 열림 / 미룸 으로 나눔.
  그룹마다 상태 낱말이 달라 STATES 에서 맞춘다. 모르는 낱말은 '모름' 으로 나오니 거기 더한다.
- 커밋: 지난 7일, 그중 기록만 고친 것(깃허브는 관리 도구만 고친 것).
- 계정: 매니저 상태 기록(이 PC, 최근 3일)에서 평균 동시 일함·답 기다림. 같은 화면이 4시간 넘게 그대로인 창은
  '묵은' 으로 따로 센다 — 섞으면 잊은 창 몇 개가 평균을 다 만든다(12-24 확인).

기록: 내 문서\\my-skills-data\\util-worker-foreman\\group-review.jsonl (PC 마다). 숫자만 적고 할 일 내용은 적지 않는다.
까닭과 첫 점검: docs/reviews/groups-audit-2026-12-24.md
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "_shared"))

GROUPS = ("홈페이지", "투자", "옵시디언", "깃허브")
REPOS = {"홈페이지": ("HomePage",), "투자": ("invest-sheet", "invest"), "옵시디언": ("leechangsu",), "깃허브": ("my-skills",)}
BOARDS = {"홈페이지": "docs/TASKS.md", "옵시디언": "reports/작업관리/TASKS.md", "깃허브": "docs/TASKS.md"}
STATES = {
    "끝남": ("완료", "병합", "마무리", "그만둠", "취소"),
    "닫기 기다림": ("선생님", "교사", "보고됨", "결정 대기"),
    "열림": ("대기", "진행", "검토", "막힘", "열림", "MR중", "프로젝트"),
    "미룸": ("제안", "보류"),
}
MANAGER_TOOLS = {"util-chrome-profiles", "util-worker-foreman", "util-ai-delegate"}
STALE_HOURS = 4
GAP = 120.0


def group_repo(base: Path, group: str) -> Path:
    """그 그룹 저장소의 이 PC 폴더. 집·학교 PC 이름이 달라(투자 invest-sheet·invest, 옵시디언은 문서 폴더) 있는 것을 고른다."""
    raw = ""
    try:
        sys.path.insert(0, str(ROOT / "skills" / "util-worker-foreman"))
        import handoff
        raw = (handoff._load_json(handoff.manager_shared_dir() / "config.json").get("group_repos") or {}).get(group, "")
    except Exception:                           # 매니저 설정을 못 읽으면 아래 이름만으로
        pass
    for name in (*REPOS[group], *(c.strip() for c in raw.split(";") if c.strip() and "://" not in c)):
        p = Path(os.path.expandvars(name))
        p = p if p.is_absolute() else base / p
        if (p / ".git").exists():
            return p
    return base / REPOS[group][0]


def bucket(state: str) -> str:
    s = re.sub(r"^[RPT]\s*(?:\([^)]*\)\s*)?·\s*", "", state.replace("*", "").strip())
    for name, words in STATES.items():
        if s.startswith(words):
            return name
    return "모름"


def board_states(text: str) -> list[str]:
    """마크다운 작업판 → 줄마다 상태 칸 글. 상태 칸은 바로 앞 머리줄의 '상태' 자리(표마다 다름)."""
    out, col = [], None
    for line in text.splitlines():
        if not line.startswith("|"):
            col = None if not line.strip() else col
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        head = [i for i, c in enumerate(cells) if re.search(r"(?:^|·\s*)상태$", c)]
        if head:
            col = head[0] - len(cells)          # 뒤에서 세면 본문에 | 가 섞여도 맞음
        elif col is not None and re.match(r"\**[A-Z]+\d", cells[0]) and len(cells) >= -col:
            out.append(cells[col])
    return out


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), "-c", "core.quotepath=false", *args], capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode("utf-8", "replace").strip()[:200])
    return r.stdout.decode("utf-8", "replace")


def record_only(group: str, files: list[str]) -> bool:
    if group == "깃허브":
        skills = {f.split("/")[1] for f in files if f.startswith("skills/")}
        return bool(skills) and skills <= MANAGER_TOOLS
    if group == "옵시디언":
        return all(f.startswith(("reports/", "PKM_Rules/")) or f in ("CLAUDE.md", "WORKER_START.md") for f in files)
    return all(f.startswith("docs/") or f.lower().endswith(".md") for f in files)


def cut_short(repo: Path) -> bool:
    """얕게 받은 사본이고 가장 오래된 커밋이 7일 안이면 참 — 그대로 세면 적게 나온다(클라우드 작업자 폴더가 그렇다)."""
    if git(repo, "rev-parse", "--is-shallow-repository").strip() != "true":
        return False
    oldest = min(int(t) for t in git(repo, "log", "origin/main", "--format=%ct").split())
    return oldest > datetime.now().timestamp() - 7 * 86400


def commits(group: str, repo: Path) -> dict:
    if cut_short(repo):
        return {"커밋 못 셈": "얕은 사본 — `git fetch --shallow-since=<8일 전 날짜> origin main` 뒤 다시"}
    out = git(repo, "log", "origin/main", "--since=7 days ago", "--no-merges", "--name-only", "--format=%x01")
    sets = [[f for f in b.splitlines() if f] for b in out.split("\x01")[1:]]
    sets = [s for s in sets if s]
    return {"커밋": len(sets), "기록만": sum(record_only(group, s) for s in sets)}


def invest_states(repo: Path) -> list[str]:
    """투자 작업판은 구글 시트 탭. 상태 칸만 읽는다."""
    from skill_env import load_env
    load_env(skill="personal-invest-sheet")
    sys.path.insert(0, str(repo / "scripts"))
    import sheet_io
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.service_account import Credentials
    from urllib.parse import quote
    sheet_id, cred = sheet_io.config()
    creds = Credentials.from_service_account_file(cred, scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"])
    http = AuthorizedSession(creds)
    out: list[str] = []
    for tab in ("📋 작업판", "📦 작업판 보관"):
        url = f"https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}/values/{quote(chr(39) + tab + chr(39) + '!A2:L')}"
        r = http.get(url, timeout=20)
        r.raise_for_status()
        rows = r.json().get("values", [])
        col = rows[0].index("상태")
        out += [row[col] for row in rows[1:] if len(row) > col and row[0].strip()]
    return out


def account_numbers(records: list[dict]) -> dict[str, dict]:
    """상태 기록 → 그룹별 평균 동시 일함·답 기다림과 그중 묵은 것. 줄 사이가 벌어지면(꺼 둠) 120초까지만 센다."""
    cur: dict[str, dict] = {}
    since: dict[str, list] = {}                 # 창 → [상태, 본 시간(초)]
    total, last = 0.0, None
    sums: Counter = Counter()
    names: dict[str, set] = {}
    for rec in records:
        t = datetime.strptime(rec["t"], "%Y-%m-%d %H:%M:%S")
        dt = min(max((t - last).total_seconds(), 0.0), GAP) if last else 0.0
        last = t
        total += dt
        for k, v in cur.items():
            if v.get("open") and k in since:
                since[k][1] += dt
                kind, g = since[k][0][0], v.get("group")
                if kind in ("run", "ask"):
                    sums[g, kind, since[k][1] > STALE_HOURS * 3600] += dt
        if rec.get("full"):
            cur = {}
        cur.update(rec.get("w") or {})
        for k in rec.get("gone") or ():
            cur.pop(k, None)
        for k, v in cur.items():
            names.setdefault(v.get("group"), set()).add(v.get("name"))
            if not v.get("open"):
                since.pop(k, None)
            elif v.get("kind") != "unread":     # 잠깐 못 읽은 것은 앞 상태가 이어진 것으로 봄
                key = (v.get("kind"), v.get("chat_title"))
                if since.get(k, [None])[0] != key:
                    since[k] = [key, 0.0]
    if not total:
        return {}
    return {g: {"계정": len(names.get(g, ())),
                "일함": round(sums[g, "run", False] / total, 2), "묵은 일함": round(sums[g, "run", True] / total, 2),
                "기다림": round(sums[g, "ask", False] / total, 2), "묵은 기다림": round(sums[g, "ask", True] / total, 2),
                "본 시간": round(total / 3600, 1)} for g in GROUPS}


def read_state_logs(folder: Path) -> list[dict]:
    out = []
    for f in sorted(folder.glob("20??-??-??.jsonl")):
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def done_board(group: str, repo: Path) -> str:
    """끝난 줄을 따로 옮겨 둔 파일(홈페이지 T183: docs/TASKS_DONE.md). 없으면 빈 글 — 빼고 세면 '끝남' 이 줄어 보인다."""
    try:
        return git(repo, "show", "origin/main:" + BOARDS[group].replace("TASKS.md", "TASKS_DONE.md"))
    except RuntimeError:
        return ""


def collect(base: Path, state: Path, fetch: bool = True) -> dict[str, dict]:
    acc = account_numbers(read_state_logs(state)) if state.is_dir() else {}
    out = {}
    for g in GROUPS:
        repo, row = group_repo(base, g), {}
        try:
            if fetch:
                git(repo, "fetch", "-q", "origin")
            row.update(commits(g, repo))
            text = None if g == "투자" else git(repo, "show", f"origin/main:{BOARDS[g]}")
            states = invest_states(repo) if text is None else board_states(text) + board_states(done_board(g, repo))
            row["할 일"] = dict(Counter(bucket(s) for s in states))
            if text is not None:
                row["작업판 글자"] = len(text)
        except Exception as e:                  # 한 그룹을 못 읽어도 나머지는 센다
            row["못 읽음"] = f"{type(e).__name__}: {e}"[:160]
        row.update(acc.get(g, {}))
        out[g] = row
    return out


def table(data: dict[str, dict]) -> str:
    lines = ["| 그룹 | 끝남 | 닫기 기다림 | 열림 | 미룸 | 모름 | 7일 커밋(기록만) | 계정 | 일함(묵은) | 답 기다림(묵은) |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for g, r in data.items():
        s = r.get("할 일", {})
        cells = [str(s.get(k, 0)) if s else "?" for k in ("끝남", "닫기 기다림", "열림", "미룸", "모름")]
        cells += [f"{r.get('커밋', '?')} ({r.get('기록만', '?')})", str(r.get("계정", "?")),
                  f"{r.get('일함', '?')} ({r.get('묵은 일함', '?')})", f"{r.get('기다림', '?')} ({r.get('묵은 기다림', '?')})"]
        lines.append(f"| {g} | " + " | ".join(cells) + " |")
    lines += [f"⚠ {g} 못 읽음 — {r['못 읽음']}" for g, r in data.items() if "못 읽음" in r]
    lines += [f"⚠ {g} 커밋 못 셈 — {r['커밋 못 셈']}" for g, r in data.items() if "커밋 못 셈" in r]
    return "\n".join(lines)


def save(path: Path, day: str, data: dict) -> None:
    old = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    keep = [x for x in old if x.strip() and json.loads(x).get("날짜") != day]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([*keep, json.dumps({"날짜": day, "그룹": data}, ensure_ascii=False)]) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--history", action="store_true")
    ap.add_argument("--no-fetch", action="store_true", help="원격을 새로 받지 않고 지금 가진 것으로")
    a = ap.parse_args(argv)
    from skill_env import data_dir
    log = data_dir("util-worker-foreman") / "group-review.jsonl"
    if a.history:
        for line in log.read_text(encoding="utf-8").splitlines() if log.exists() else []:
            rec = json.loads(line)
            print(f"\n## {rec['날짜']}\n{table(rec['그룹'])}")
        return 0
    data = collect(ROOT.parent, data_dir("util-chrome-profiles") / "state", fetch=not a.no_fetch)
    print(table(data))
    if a.save:
        save(log, f"{datetime.now():%Y-%m-%d}", data)
        print("기록함:", log)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
