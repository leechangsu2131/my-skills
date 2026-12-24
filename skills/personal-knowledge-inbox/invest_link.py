"""옵시디언 투자 노트 ↔ 투자 시스템(invest 저장소) 잇기 (ISSUE-011).

원본은 한 곳에만 둔다: 영상·책 = 볼트, 규칙·열린 질문·투자 사고 노트 = invest 저장소, 숫자 = 투자시트.
    python invest_link.py page --vault <볼트 작업 폴더>     # 지금 규칙·열린 질문을 볼트 노트 한 장으로(통째로 다시 만듦)
    python invest_link.py answers [--vault <볼트>]          # '내 답'이 적혔는데 투자 사고 노트로 안 옮긴 것
--vault 를 안 주면 이 PC 의 볼트를 읽는다. page 는 볼트 폴더에 바로 쓰지 말고 볼트 작업용 worktree 를 준다.
옮긴 답 끝에는 `(→ 투자 사고 노트 G)` 처럼 표시한다. 그 표시가 없으면 answers 에 계속 나온다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent
INVEST = SKILL_DIR.parents[2] / "invest"   # my-skills 옆에 받아 둔 저장소
RULES, OPEN = "docs/11_원칙_위계.md", "docs/00_총괄_투자시스템.md"
NOTES = Path("10_NOTE/투자")
PAGE = "투자 시스템 - 지금 규칙과 열린 질문.md"
ANSWER = re.compile(r"^\s*[-*]\s*\**내 답\**\s*(?:\([^)]*\))?\s*:\**[ \t]*(\S.*)$")
MOVED = "→ 투자 사고 노트"


def git_text(repo: Path, path: str) -> str:
    """원격 main 의 글. 작업 폴더에 남이 고치던 것이 섞이지 않게 파일을 바로 읽지 않는다."""
    got = subprocess.run(["git", "-C", str(repo), "show", f"origin/main:{path}"], capture_output=True)
    if got.returncode:
        raise SystemExit(f"invest 저장소에서 {path} 를 못 읽음: {got.stderr.decode('utf-8', 'replace').strip()}")
    return got.stdout.decode("utf-8")


def table_after(text: str, heading: str) -> list[list[str]]:
    """제목 줄 다음 첫 표의 데이터 줄들. 제목이나 표가 없으면 멈춘다(빈 노트를 만들지 않게)."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("#") and heading in line), None)
    if start is None:
        raise SystemExit(f"제목을 못 찾음: {heading}")
    rows: list[list[str]] = []
    for line in lines[start + 1:]:
        if line.startswith("|"):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
        elif rows or line.startswith("#"):
            break
    if len(rows) < 3:
        raise SystemExit(f"표를 못 찾음: {heading}")
    return rows[2:]


def open_questions(text: str) -> list[tuple[str, str]]:
    return [(r[0], r[1]) for r in table_after(text, "투자 판단") if not re.search(r"해결 20\d\d", r[1])]


def mentions(vault: Path, ids: list[str]) -> dict[str, list[str]]:
    """열린 질문 번호를 적어 둔 볼트 투자 노트 이름."""
    found: dict[str, list[str]] = {i: [] for i in ids}
    for path in sorted((vault / NOTES).rglob("*.md")):
        if path.name == PAGE:
            continue
        text = re.sub(r"https?://\S+", " ", path.read_text(encoding="utf-8", errors="replace"))   # 주소 속 글자는 번호가 아님
        seen = set(re.findall(r"(?<![A-Za-z0-9_-])J\d+(?![A-Za-z0-9_])", text))
        for i in seen & set(ids):
            found[i].append(path.stem)
    return found


def page_text(rules: str, overview: str, vault: Path, today: str) -> str:
    questions = open_questions(overview)
    linked = mentions(vault, [q[0] for q in questions])
    out = ["---", "domain: 투자", "engine: concept", "topic: [원칙, 전략]", "type: 리소스", "---", f"# {PAGE[:-3]}", "",
           f"투자 저장소에서 자동으로 옮긴 사본이다({today}). **여기서 고치지 않는다.** 다시 만들면 지워진다. "
           "규칙과 열린 질문을 바꾸려면 Claude에게 말한다.", "",
           "영상이나 책을 보고 든 생각이 아래 어디에 닿는지 볼 때 쓴다. 생각은 그 영상·책 노트에 `내 답:`으로 적거나 Claude에게 말로 한다.", "",
           "## 아직 정하지 않은 질문", "", "| 번호 | 질문 | 이어지는 볼트 노트 |", "|---|---|---|"]
    out += [f"| {i} | {q} | {' '.join(f'[[{n}]]' for n in linked[i])} |" for i, q in questions]
    out += ["", "## 지금 규칙", "", "| 영역 | 규칙 번호 | 요지 |", "|---|---|---|"]
    out += ["| " + " | ".join(r[:3]) + " |" for r in table_after(rules, "영역별 규칙")]
    return "\n".join(out) + "\n"


def waiting_answers(vault: Path) -> list[tuple[str, str, str]]:
    """(노트, 가장 가까운 위 제목, 답) — 아직 안 옮긴 것만."""
    out = []
    for path in sorted((vault / NOTES).rglob("*.md")):
        title = ""
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("#"):
                title = line.lstrip("# ").strip()
            elif (m := ANSWER.match(line)) and MOVED not in line:
                out.append((path.stem, title, m[1].strip()))
    return out


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="옵시디언 투자 노트 ↔ 투자 시스템")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("page")
    p.add_argument("--vault", type=Path, required=True, help="볼트 작업용 worktree")
    p = sub.add_parser("answers")
    p.add_argument("--vault", type=Path)
    args = parser.parse_args(argv)
    vault = args.vault
    if vault is None:
        from collect import vault_path
        vault = vault_path()
    if not (vault / NOTES).is_dir():
        raise SystemExit(f"볼트에 {NOTES.as_posix()} 폴더가 없음: {vault}")
    if args.cmd == "answers":
        rows = waiting_answers(vault)
        print("\n".join(f"{note} › {title}\n  {answer}" for note, title, answer in rows) or "옮길 답 없음")
        return 0
    if subprocess.run(["git", "-C", str(INVEST), "fetch", "-q", "origin", "main"]).returncode:
        raise SystemExit("invest 저장소를 새로 못 받음 — 옛 규칙으로 만들지 않고 멈춤")
    text = page_text(git_text(INVEST, RULES), git_text(INVEST, OPEN), vault, dt.date.today().isoformat())
    target = vault / NOTES / PAGE
    target.write_text(text, encoding="utf-8", newline="\n")
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
