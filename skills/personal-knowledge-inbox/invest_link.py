"""옵시디언 투자 노트 ↔ 투자 시스템(invest 저장소) 잇기 (ISSUE-011).

원본은 한 곳에만 둔다: 영상·책 = 볼트, 규칙·열린 질문·투자 사고 노트 = invest 저장소, 숫자 = 투자시트.
    python invest_link.py page --vault <볼트 작업 폴더>     # 지금 규칙·열린 질문을 볼트 노트 한 장으로(통째로 다시 만듦)
    python invest_link.py answers [--vault <볼트>]          # '내 답'이 적혔는데 투자 사고 노트로 안 옮긴 것
    python invest_link.py check <맞춰보기 표.md> [--cover <노트.md>]   # 볼트 글 ↔ 저장소 글 표를 채점(references/merge-notes.md)
--vault 를 안 주면 이 PC 의 볼트를 읽는다. page 는 볼트 폴더에 바로 쓰지 말고 볼트 작업용 worktree 를 준다.
옮긴 답 끝에는 `(→ 투자 사고 노트 G)` 처럼 표시한다. 그 표시가 없으면 answers 에 계속 나온다.
"""
from __future__ import annotations

import argparse
from collections import Counter
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent
INVEST = next((p for n in ("invest-sheet", "invest") if (p := SKILL_DIR.parents[2] / n).is_dir()), SKILL_DIR.parents[2] / "invest-sheet")   # my-skills 옆에 받아 둔 저장소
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


COLUMNS = ["번호", "볼트 노트", "볼트 글", "누구 말", "저장소 파일", "저장소 글", "판정", "찾아본 낱말", "까닭"]
VERDICTS, WHO = ("이미 있음", "일부만", "부딪힘", "없음"), ("본인", "책", "영상", "모름")


def squash(text: str) -> str:
    """띄어쓰기·꾸밈 기호를 빼고 견준다."""
    return re.sub(r"[\s*_`\\|~]+", "", text)


def check_table(text: str, notes: dict[str, str], docs: dict[str, str], cover: str | None = None) -> tuple[list[str], list[str], int]:
    """(틀린 것, 다시 볼 것, 줄 수). 뜻이 맞는지는 못 본다 — 글이 정말 거기 있는지, 찾아보고 '없음'이라 했는지만."""
    rows = [[c.strip() for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]] for line in text.splitlines() if line.strip().startswith("|")]
    start = next((i for i, r in enumerate(rows) if r == COLUMNS), None)
    if start is None:
        return [f"표 머리가 다름. 이대로: | {' | '.join(COLUMNS)} |"], [], 0
    bad, look, body = [], [], [r for r in rows[start + 1:] if not set("".join(r)) <= set("-: ")]
    for r in body:
        no = r[0] if r else "?"
        if len(r) != len(COLUMNS):
            bad.append(f"{no}: 칸이 {len(r)}개(9개여야 함)")
            continue
        _, note, quote, who, file, target, verdict, words, why = r
        name = note.strip("[]")
        if name not in notes:
            bad.append(f"{no}: 볼트에 없는 노트 '{name}'")
        elif len(squash(quote)) < 4 or squash(quote) not in squash(notes[name]):
            bad.append(f"{no}: 볼트 글이 그 노트에 그대로 없음")
        if who not in WHO:
            bad.append(f"{no}: 누구 말 칸은 {'/'.join(WHO)}")
        if verdict not in VERDICTS:
            bad.append(f"{no}: 판정 칸은 {'/'.join(VERDICTS)}")
        if not why:
            bad.append(f"{no}: 까닭이 비었음")
        if verdict == "없음":
            terms = [w.strip() for w in words.split(",") if w.strip()]
            if len(terms) < 3:
                bad.append(f"{no}: '없음'이면 찾아본 낱말을 쉼표로 셋 이상")
            hits = {f"{w}→{f}" for w in terms for f, t in docs.items() if len(w) > 1 and "/logs/" not in f and squash(w) in squash(t)}
            if hits:
                look.append(f"{no}: '없음'인데 낱말이 있음 — 열어 보고 까닭에 적기: {', '.join(sorted(hits)[:6])}")
        elif verdict in VERDICTS:
            if file not in docs:
                bad.append(f"{no}: 저장소에 없는 파일 '{file}'")
            elif len(squash(target)) < 6 or squash(target) not in squash(docs[file]):
                bad.append(f"{no}: 저장소 글이 그 파일에 그대로 없음")
            elif any(l.lstrip().startswith("#") and squash(target) in squash(l) for l in docs[file].splitlines()):
                look.append(f"{no}: 저장소 글이 제목뿐 — 행동을 시키는 문장을 대거나, 그런 문장이 없으면 '없음': {target[:30]}")
    used = Counter((r[4], squash(r[5])) for r in body if len(r) == len(COLUMNS) and r[6] == "일부만")
    look += [f"저장소의 한 문장을 '일부만'에 {n}번 씀 — 억지로 잇지 않았나, 아니면 '없음': {target[:40]}" for (_, target), n in used.items() if n >= 3]
    if cover is not None:
        quoted = [squash(r[2]) for r in body if len(r) == len(COLUMNS)]
        for line in cover.splitlines():
            item = re.match(r"\s*(?:\d+\.|[-*])\s+(.{8,})", line)
            flat = squash(item[1]) if item else ""
            words_left = squash(re.sub(r"\[\[[^\]]*\]\]|https?://\S+", "", item[1])) if item else ""
            if len(words_left) >= 4 and not any(q and (q in flat or flat in q) for q in quoted):
                look.append(f"빠진 줄: {item[1].strip()[:60]}")
    return bad, look, len(body)


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="옵시디언 투자 노트 ↔ 투자 시스템")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("page")
    p.add_argument("--vault", type=Path, required=True, help="볼트 작업용 worktree")
    p = sub.add_parser("check")
    p.add_argument("table", type=Path)
    p.add_argument("--cover", type=Path, help="이 노트의 목록 줄이 표에 다 들어갔는지도 본다")
    p.add_argument("--vault", type=Path)
    p = sub.add_parser("answers")
    p.add_argument("--vault", type=Path)
    args = parser.parse_args(argv)
    vault = args.vault
    if vault is None:
        from collect import vault_path
        vault = vault_path()
    if not (vault / NOTES).is_dir():
        raise SystemExit(f"볼트에 {NOTES.as_posix()} 폴더가 없음: {vault}")
    if args.cmd == "check":
        notes = {f.stem: f.read_text(encoding="utf-8", errors="replace") for f in vault.rglob("*.md") if ".git" not in f.parts}
        docs = {f.relative_to(INVEST).as_posix(): f.read_text(encoding="utf-8") for f in (INVEST / "docs").rglob("*.md")}
        cover = args.cover.read_text(encoding="utf-8") if args.cover else None
        bad, look, n = check_table(args.table.read_text(encoding="utf-8-sig"), notes, docs, cover)
        print("\n".join([f"✗ {x}" for x in bad] + [f"? {x}" for x in look]))
        print(f"{n}줄 · 틀림 {len(bad)} · 다시 볼 것 {len(look)}")
        return 1 if bad or not n else 0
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
