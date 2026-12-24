"""skills/*/SKILL.md 의 앞머리(frontmatter)를 읽어 루트 CATALOG.md 를 다시 만든다.

카탈로그는 손으로 고치지 않는다. 스킬 정보는 각 스킬의 SKILL.md 에만 적고, 이 스크립트로 모은다.

    python tools/build_catalog.py           # CATALOG.md 갱신
    python tools/build_catalog.py --check   # 형식 점검만 (SKILL.md·ISSUES.md 누락, 앞머리 항목 누락)

점검은 두 가지로 나뉜다.
  - 문제: 형식 위반. 있으면 종료값 1.
  - 경고: git 이 추적 중인 tmp*·generated_rows*·*.pdf 같은 결과물. 알려 주기만 하고 종료값은 바꾸지 않는다.
  - 경고: 나이스처럼 여러 스킬이 함께 다루는 화면을 코드로 만지는데 SKILL.md 에 노하우 정리본
    (docs/knowhow/<분야>.md) 안내가 없는 스킬. 새 스킬을 만들 때 지난 기록을 알고 만들게 하려는 것.

SKILL.md 앞머리 형식 (docs/templates/SKILL.md 참고):
    ---
    name: 스킬폴더명
    description: AI가 언제 이 스킬을 쓸지 판단하는 설명
    metadata:
      category: 학교 행정 | 학생 기록·평가 | 수업·교사 도구 | 홈페이지 | 개인·생활 | 공통 유틸
      status: 운영 | 개발 | 보관 | 확인 필요
      version: v1.0.0        # 없으면 생략
      summary: 사람이 읽는 한두 문장 설명 (카탈로그에 표시)
    ---
"""
from __future__ import annotations

import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
CATALOG = ROOT / "CATALOG.md"

CATEGORY_ORDER = ["학교 행정", "학생 기록·평가", "수업·교사 도구", "홈페이지", "개인·생활", "공통 유틸"]
CATEGORY_ICON = {"학교 행정": "🏫", "학생 기록·평가": "📝", "수업·교사 도구": "📚", "홈페이지": "🌐",
                 "개인·생활": "👤", "공통 유틸": "🛠️"}
STATUS_ICON = {"운영": "✅ 운영", "개발": "🔧 개발", "보관": "📦 보관", "확인 필요": "❔ 확인 필요"}
REQUIRED_META = ("category", "status", "summary")
SKIP_DIRS = {"_shared"}

# 저장소에 올라가 있으면 안 되는 결과물·임시 파일 (이름이 이걸로 시작하거나 끝나는 파일·폴더)
ARTIFACT_PREFIXES = ("tmp", "generated_rows")
ARTIFACT_SUFFIXES = (".pdf",)


def read_frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8-sig")
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}
    return yaml.safe_load(parts[1]) or {}


def open_issue_count(issues: Path) -> int:
    """ISSUES.md 의 '진행 중' 절에 있는 ### 항목 수."""
    if not issues.is_file():
        return 0
    text = issues.read_text(encoding="utf-8-sig")
    m = re.search(r"^## [^\n]*진행 중[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return len(re.findall(r"^### ", m.group(1), re.M)) if m else 0


def collect() -> tuple[list[dict], list[str]]:
    rows, problems = [], []
    for d in sorted(p for p in SKILLS.iterdir() if p.is_dir() and p.name not in SKIP_DIRS):
        if not any(d.iterdir()):
            continue  # 빈 폴더
        skill_md, issues = d / "SKILL.md", d / "ISSUES.md"
        if not skill_md.is_file():
            problems.append(f"{d.name}: SKILL.md 없음")
            continue
        fm = read_frontmatter(skill_md)
        meta = fm.get("metadata") or {}
        for key in ("name", "description"):
            if not fm.get(key):
                problems.append(f"{d.name}: 앞머리 '{key}' 없음")
        for key in REQUIRED_META:
            if not meta.get(key):
                problems.append(f"{d.name}: metadata.{key} 없음")
        if meta.get("category") and meta["category"] not in CATEGORY_ORDER:
            problems.append(f"{d.name}: 알 수 없는 category '{meta['category']}'")
        if not issues.is_file():
            problems.append(f"{d.name}: ISSUES.md 없음")
        rows.append({
            "dir": d.name,
            "category": meta.get("category", "공통 유틸"),
            "status": meta.get("status", "확인 필요"),
            "version": str(meta.get("version", "")),
            "summary": str(meta.get("summary") or fm.get("description", "")).strip(),
            "has_readme": (d / "README.md").is_file(),
            "has_knowhow": (d / "KNOWHOW.md").is_file(),
            "open_issues": open_issue_count(issues),
        })
    return rows, problems


def tracked_paths() -> list[str]:
    """git 이 추적 중인 파일 경로(저장소 기준, / 로 구분). git 을 못 쓰면 빈 목록."""
    try:
        result = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return []
    return [p for p in result.stdout.decode("utf-8", "replace").split("\0") if p]


def find_artifacts(paths: list[str]) -> list[str]:
    """추적 중인 경로에서 결과물·임시 파일처럼 보이는 것을 묶어 경고 글로 돌려준다.

    폴더 이름이 걸리면 그 폴더 하나로 묶어 파일 수를 센다(파일마다 한 줄씩 늘어놓지 않음).
    """
    groups: dict[str, int] = {}
    for path in paths:
        parts = path.split("/")
        for i, part in enumerate(parts):
            low = part.lower()
            is_last = i == len(parts) - 1
            if low.startswith(ARTIFACT_PREFIXES) or (is_last and low.endswith(ARTIFACT_SUFFIXES)):
                key = "/".join(parts[: i + 1]) + ("" if is_last else "/")
                groups[key] = groups.get(key, 0) + 1
                break
    return [
        f"{key} — 결과물·임시 파일로 보이는데 git 이 추적 중" + (f" (파일 {n}개)" if key.endswith("/") else "")
        for key, n in sorted(groups.items())
    ]


# 분야별 노하우 정리본과, 스킬 코드가 그 분야 화면을 만진다고 볼 표시(docs/knowhow/README.md)
KNOWHOW = {
    "docs/knowhow/neis.md": re.compile(r"gbe\.neis\.go\.kr|doOpenMenuToMdi|openMdiMenu"),
    "docs/knowhow/transcription.md": re.compile(r"faster_whisper|WhisperModel"),
}
CODE_SUFFIXES = (".py", ".js", ".mjs", ".ts")


def untracked_paths() -> list[str]:
    """아직 git add 안 한 새 파일(.gitignore 제외). 새 스킬을 커밋 전에 점검하려고."""
    try:
        result = subprocess.run(["git", "ls-files", "-z", "--others", "--exclude-standard"],
                                cwd=ROOT, capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return []
    return [p for p in result.stdout.decode("utf-8", "replace").split("\0") if p]


def find_missing_knowhow(paths: list[str]) -> list[str]:
    """그 분야 화면을 코드로 만지는데 SKILL.md 가 노하우 정리본을 가리키지 않는 스킬을 경고 글로."""
    hits: dict[tuple[str, str], bool] = {}
    for path in paths:
        parts = path.split("/")
        if len(parts) < 3 or parts[0] != "skills" or parts[1].startswith("_") or not path.endswith(CODE_SUFFIXES):
            continue
        try:
            text = (ROOT / path).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for doc, pattern in KNOWHOW.items():
            if (parts[1], doc) not in hits and pattern.search(text):
                hits[(parts[1], doc)] = True
    out = []
    for skill, doc in sorted(hits):
        skill_md = SKILLS / skill / "SKILL.md"
        body = skill_md.read_text(encoding="utf-8", errors="ignore") if skill_md.is_file() else ""
        if Path(doc).name not in body:
            out.append(f"skills/{skill} — 코드가 {Path(doc).stem} 화면을 다루는데 SKILL.md 에 `{doc}` 안내가 없음"
                       f" → 만들기 전에 그 정리본(§0·참고 구현)을 읽고, SKILL.md 맨 위에 안내 한 줄")
    return out


# 새 이슈마다 '→ 노하우:' 줄(옮긴 곳 또는 '없음') — 옮길 게 있나 한 번은 판단하게(교사 결정 2026-12-09).
# 그 전 이슈는 경고하지 않는다.
KNOWHOW_LINE_FROM = "2026-12-10"
KIND_LINE_FROM = "2026-12-25"   # '종류' 줄 — 이미 종류를 쓰는 스킬만. 같은 요구가 몇 번째인지 tools/fix_context.py 가 셈(교사 승인 2026-12-25)
KNOWHOW_MAX_LINES = 60   # 노하우는 간략하게 — 자세한 것은 이슈를 가리킨다
_ISSUE_HEAD = re.compile(r"^### (ISSUE-[^:\s]+)[^\n]*?\((\d{4}-\d{2}-\d{2})", re.M)


def find_knowhow_gaps(skills: Path) -> list[str]:
    """새 이슈 항목에 '→ 노하우:' 줄이 없거나, KNOWHOW.md 가 너무 길면 경고 글로."""
    out = []
    for d in sorted(p for p in skills.iterdir() if p.is_dir() and p.name not in SKIP_DIRS):
        issues = d / "ISSUES.md"
        if issues.is_file():
            text = issues.read_text(encoding="utf-8-sig", errors="ignore")
            heads = list(_ISSUE_HEAD.finditer(text))
            uses_kind = "\n- **종류**" in text
            for i, m in enumerate(heads):
                if m.group(2) < KNOWHOW_LINE_FROM:
                    continue
                body = text[m.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
                body = re.split(r"^## ", body, maxsplit=1, flags=re.M)[0]
                if uses_kind and m.group(2) > KIND_LINE_FROM and "- **종류**" not in body:
                    out.append(f"skills/{d.name}/ISSUES.md {m.group(1)} — '- **종류**: …'(비슷한 요구끼리 같은 이름, 없으면 '없음') 줄이 없음 "
                               f"→ python tools/fix_context.py --kinds {d.name}")
                if "→ 노하우" not in body:
                    out.append(f"skills/{d.name}/ISSUES.md {m.group(1)} — '→ 노하우: KNOWHOW.md §N'(또는 SKILL.md '고칠 때', 없으면 '→ 노하우: 없음') 줄이 없음")
        knowhow = d / "KNOWHOW.md"
        if knowhow.is_file():
            n = len(knowhow.read_text(encoding="utf-8", errors="ignore").splitlines())
            if n > KNOWHOW_MAX_LINES:
                out.append(f"skills/{d.name}/KNOWHOW.md — {n}줄(권장 {KNOWHOW_MAX_LINES}줄 안) → 한 줄 규칙 + '→ ISSUE-N' 으로 줄이기")
    return out


def print_warnings(warnings: list[str]) -> None:
    if not warnings:
        return
    print("\n⚠ 경고 (점검은 통과하지만 확인이 필요해요):\n  " + "\n  ".join(warnings))
    if any("결과물·임시 파일" in w for w in warnings):
        print("  → 필요 없는 결과물이면 교사 확인 뒤 `git rm --cached` 로 추적을 끊고 .gitignore 에 넣으세요. 학생 기록·저작물이 섞였는지도 보세요.")


def cell(text: str) -> str:
    return re.sub(r"\s+", " ", text).replace("|", "\\|")


def render(rows: list[dict]) -> str:
    out = [
        "# 스킬 카탈로그",
        "",
        "> 이 파일은 `python tools/build_catalog.py`로 자동 생성된다. 직접 고치지 말고 각 스킬의 `SKILL.md` 앞머리(`metadata`)를 고친 뒤 다시 실행한다.",
        f"> 생성일: {date.today().isoformat()} · 스킬 {len(rows)}개",
        "",
        "## 빠른 찾기",
        "",
    ]
    counts = {c: sum(r["category"] == c for r in rows) for c in CATEGORY_ORDER}
    out += [f"- [{CATEGORY_ICON[c]} {c}](#{c.replace(' ', '-').replace('·', '')}) — {counts[c]}개" for c in CATEGORY_ORDER if counts[c]]
    for cat in CATEGORY_ORDER:
        items = [r for r in rows if r["category"] == cat]
        if not items:
            continue
        out += ["", f"## {cat}", "", "| 스킬 | 상태 | 버전 | 할 수 있는 일 | 문서 |", "|---|---|---|---|---|"]
        for r in items:
            base = f"skills/{r['dir']}"
            docs = [f"[SKILL]({base}/SKILL.md)",
                    f"[이슈]({base}/ISSUES.md)" + (f" 🔵{r['open_issues']}" if r["open_issues"] else "")]
            if r["has_knowhow"]:
                docs.append(f"[노하우]({base}/KNOWHOW.md)")
            if r["has_readme"]:
                docs.append(f"[README]({base}/README.md)")
            out.append(f"| `{r['dir']}` | {STATUS_ICON.get(r['status'], r['status'])} | {cell(r['version']) or '-'} "
                       f"| {cell(r['summary'])} | {' · '.join(docs)} |")
    out += ["", "## 범례", "",
            "| 상태 | 의미 |", "|---|---|",
            "| ✅ 운영 | 실제로 사용 중 |", "| 🔧 개발 | 만드는 중이거나 미완성 |",
            "| 📦 보관 | 더 이상 쓰지 않지만 참고용으로 둠 |", "| ❔ 확인 필요 | 상태를 아직 정하지 않음 |",
            "", "🔵 숫자 = `ISSUES.md`의 '진행 중' 항목 수", ""]
    return "\n".join(out)


def main() -> int:
    # 출력이 다른 프로그램으로 넘어가면 윈도우는 cp949 로 써서 '⚠' 에서 멈춘다(T24 검토 🔴) → utf-8 로
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    rows, problems = collect()
    paths = tracked_paths()
    warnings = (find_artifacts(paths) + find_missing_knowhow(paths + untracked_paths())
                + find_knowhow_gaps(SKILLS))
    if "--check" in sys.argv:
        print("\n".join(problems) or "문제 없음")
        print_warnings(warnings)
        return 1 if problems else 0
    CATALOG.write_text(render(rows), encoding="utf-8")
    print(f"CATALOG.md 갱신: 스킬 {len(rows)}개")
    if problems:
        print("점검 필요:\n  " + "\n  ".join(problems))
    print_warnings(warnings)
    return 0


if __name__ == "__main__":
    sys.exit(main())
