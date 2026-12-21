"""고치기 전에 '앞 고침 경험'을 모은다 — 같은 함수·낱말을 최근에 고친 커밋, 그 이슈의 상태·노하우, 실제로 버텼는지(확인 신호).

교사 결정 2026-12-22("고칠 때 직전에 비슷한 것 고친것 관련 보면서 경험이 이어지는 구조 … 설계를 잘 해야할듯"):
같은 '소진된 것 모두 이어서'를 156 → 167 → 179 세 번 고쳤는데, 179 를 시작할 때 156 고침이 실제로는 '기한 지남'으로
계속 실패하고 있다는 것이 저절로 안 보였다. 이 도구의 출력을 고치는 지시서 '## 앞 고침 경험' 절에 그대로 붙인다.

    python tools/fix_context.py util-chrome-profiles resume_accounts check_pending_continue "소진된 것 모두 이어서"
    python tools/fix_context.py util-chrome-profiles --issue 156 --issue 167
    python tools/fix_context.py --stale util-chrome-profiles      # 고쳤는데 확인 안 됐거나 실패 중인 이슈만

읽기만 한다(git log·파일 읽기·util-chrome-profiles 는 confirm_check.py --json).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ISSUE_RE = re.compile(r"ISSUE-(\d+)")
HEAD_RE = re.compile(r"^### ISSUE-(\d+):\s*(.+)$")


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def recent_commits(skill: str, term: str, days: int) -> list[dict]:
    """그 스킬 코드(*.py·*.js)에서 term 이 들어간 줄을 더하거나 뺀 커밋(git log -G, 글자 그대로).
    ISSUES·KNOWHOW 같은 문서만 고친 커밋은 뺀다 — 이슈는 아래에서 따로 읽음."""
    out = git("log", f"--since={days}.days", "--date=format:%m-%d %H:%M", "--format=%h\t%ad\t%s",
              "-G", re.escape(term), "--", f"skills/{skill}/*.py", f"skills/{skill}/*.js")
    rows = []
    for line in out.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            rows.append({"sha": parts[0], "at": parts[1], "subject": parts[2],
                         "issues": [int(n) for n in ISSUE_RE.findall(parts[2])]})
    return rows


def parse_issues(skill: str) -> dict[int, dict]:
    """ISSUES.md → {번호: {title, state, knowhow, review}} (머리줄 아래 첫 '상태'·'노하우'·'총괄 검토' 줄)."""
    path = ROOT / "skills" / skill / "ISSUES.md"
    if not path.is_file():
        return {}
    out: dict[int, dict] = {}
    cur: dict | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = HEAD_RE.match(line)
        if m:
            cur = {"title": m.group(2).strip(), "state": "", "knowhow": "", "review": ""}
            out.setdefault(int(m.group(1)), cur)
            continue
        if cur is None:
            continue
        s = line.strip()
        if not cur["state"] and s.startswith("- **상태**"):
            cur["state"] = s.split(":", 1)[-1].strip()
        elif not cur["knowhow"] and "→ 노하우" in s:
            cur["knowhow"] = s.split("노하우", 1)[-1].lstrip(": ").strip()
        elif not cur["review"] and "총괄 검토" in s:
            cur["review"] = s[:200]
    return out


def knowhow_lines(skill: str, issues: set[int]) -> list[str]:
    """그 스킬 KNOWHOW.md(없으면 SKILL.md '고칠 때')에서 이 이슈 번호를 가리키는 줄."""
    path = ROOT / "skills" / skill / "KNOWHOW.md"
    if not path.is_file():
        path = ROOT / "skills" / skill / "SKILL.md"
    if not path.is_file() or not issues:
        return []
    found = []
    for line in path.read_text(encoding="utf-8").splitlines():
        refs = {int(n) for n in re.findall(r"(?:→|ISSUE-|·)\s*0*(\d{2,3})\b", line)}
        if refs & issues:
            found.append(line.strip()[:300])
    return found


def confirm_results(skill: str, issues: list[int]) -> dict[int, dict]:
    """util-chrome-profiles 만: confirm_check.py --json 으로 실제로 버텼는지(ok/bad 수·마지막 실패)."""
    script = ROOT / "skills" / skill / "confirm_check.py"
    if not script.is_file() or not issues:
        return {}
    args = [sys.executable, str(script), "--json"]   # 한 번에 전부 판정하고 필요한 번호만 고름(--issue 는 하나만 받음)
    try:
        res = subprocess.run(args, cwd=script.parent, capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=120, env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
        data = json.loads(res.stdout or "{}")
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return {}
    wanted = set(issues)
    return {int(r["issue"]): r for r in data.get("results", []) if "issue" in r and int(r["issue"]) in wanted}


def confirm_line(r: dict | None) -> str:
    if not r:
        return "확인 신호: 정해 둔 것 없음"
    line = f"확인 신호: {r.get('status')} — ok {r.get('ok_count', 0)} / bad {r.get('bad_count', 0)}"
    if r.get("bad_count"):
        line += f" · 마지막 실패 {r.get('last_bad_time', '')} '{str(r.get('last_bad_sample', ''))[:60]}'"
    elif r.get("last_time"):
        line += f" · 마지막 {r.get('last_time')}"
    return line


def stale(skill: str) -> list[str]:
    """고쳤는데(🟡) 확인이 안 됐거나 실패 중인 이슈 — 새로 고치기 전에 먼저 볼 것."""
    issues = parse_issues(skill)
    yellow = [n for n, i in issues.items() if i["state"].startswith("🟡")]
    checks = confirm_results(skill, yellow)
    lines = []
    for n in sorted(yellow, reverse=True):
        r = checks.get(n)
        if r and r.get("status") == "확인됨" and not r.get("bad_count"):
            continue
        lines.append(f"- ISSUE-{n} {issues[n]['title'][:60]} — {confirm_line(r)}")
    return lines


def build(skill: str, terms: list[str], extra_issues: list[int], days: int) -> str:
    issues = parse_issues(skill)
    commits: dict[str, dict] = {}
    for term in terms:
        for c in recent_commits(skill, term, days):
            commits.setdefault(c["sha"], {**c, "terms": []})["terms"].append(term)
    nums = sorted({n for c in commits.values() for n in c["issues"]} | set(extra_issues), reverse=True)
    checks = confirm_results(skill, nums)
    out = [f"## 앞 고침 경험 (tools/fix_context.py {skill} · 최근 {days}일)", ""]
    if commits:
        out.append("### 같은 곳을 고친 커밋")
        for c in commits.values():
            out.append(f"- {c['sha']} {c['at']} {c['subject'][:120]}  ← {', '.join(c['terms'])}")
        out.append("")
    if nums:
        out.append("### 그 이슈들 — 실제로 버텼나")
        for n in nums:
            i = issues.get(n) or {"title": "(이 스킬 ISSUES.md 에 없음)", "state": "", "knowhow": "", "review": ""}
            out.append(f"- **ISSUE-{n}** {i['title'][:90]}")
            out.append(f"  - 상태: {i['state'][:120] or '?'} · {confirm_line(checks.get(n))}")
            if i["review"]:
                out.append(f"  - {i['review'][:160]}")
        kh = knowhow_lines(skill, set(nums))
        if kh:
            out += ["", "### 노하우에서 이 이슈들을 가리키는 줄"] + [f"- {k}" for k in kh[:12]]
        out.append("")
    failing = [n for n in nums if (checks.get(n) or {}).get("bad_count")]
    if failing:
        out.append(f"⚠ 앞 고침이 실제로는 실패 중: {', '.join(f'ISSUE-{n}' for n in failing)} — "
                   "새 지시서에 '왜 그때 고침이 안 버텼나'(기록 줄 그대로)를 먼저 적고 설계한다.")
    if not commits and not nums:
        out.append("(최근에 같은 곳을 고친 기록 없음)")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):   # 한국어 Windows 콘솔(cp949)에서 '—' 등으로 죽지 않게
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="고치기 전 앞 고침 경험 모으기(교사 결정 2026-12-22)")
    ap.add_argument("skill")
    ap.add_argument("terms", nargs="*", help="함수 이름·화면 문구·log 문구")
    ap.add_argument("--issue", type=int, action="append", default=[])
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--stale", action="store_true", help="고쳤는데 확인 안 됐거나 실패 중인 🟡 이슈만")
    a = ap.parse_args(argv)
    if a.stale:
        lines = stale(a.skill)
        print(f"## 확인 안 된 고침 — {a.skill} ({len(lines)}개)")
        print("\n".join(lines) or "(없음)")
        return 0
    print(build(a.skill, a.terms, a.issue, a.days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
