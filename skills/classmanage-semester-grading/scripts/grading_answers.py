"""홈페이지 HTML 수행평가 답안을 작업 폴더 `채점/` 에 내려받고, 채점 뒤에 새로 낸 답안을 찾는다.

Supabase 는 읽기만 한다(`unit_test_submissions`·`unit_test_items`). 학생은 명단 번호로만 적고 이름은 파일·화면에 쓰지 않는다.

    python grading_answers.py fetch math-3-2-5-perf soc-3-2-1-process   # 채점/<시험>_문항.json · _답안.json
    python grading_answers.py status                                    # 채점 초안 뒤에 새로 낸·다시 낸 번호

- `fetch` 는 이미 있는 답안 파일에 **더한다**: 새 번호는 넣고, 같은 번호가 다시 냈으면(제출 id 가 다르면) 나중 것으로 바꾸고 알린다.
- `status` 는 `채점/<시험>_채점초안.json` 의 `scores` 와 Supabase 제출을 맞춰 본다. 새 번호가 있으면
  `fetch` → 채점 스크립트(작업 폴더 `채점/_grade_*.py`)에 그 번호 판정 추가 → 평가계획.json `manual` → `plan.py draft`
  → `neis_grading.py levels` 미리보기 순서로 보충한다(2026-12-15: 수학 두 시험을 12-14 에 늦게 낸 학생).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from common import Supa, load_roster, names_in, resolve_term, work_root

ITEM_COLS = "test_id,no,type,topic,page,level,points,answer,grading,remedial,tutor_notes"


def grading_dir(term: str) -> Path:
    d = work_root() / term / "채점"
    d.mkdir(parents=True, exist_ok=True)
    return d


def latest_by_no(sb: Supa, tid: str, roster: list[dict], with_answers: bool) -> tuple[dict[int, dict], int]:
    """번호 → 마지막 제출. 이름이 명단과 하나로 맞는 제출만(번호만으로는 맞추지 않음 — 시험용·다른 반 제출)."""
    no = {r["name"]: r["no"] for r in roster}
    cols = "id,created_at,student_name" + (",answers" if with_answers else "")
    out, unknown = {}, 0
    for s in sorted(sb.get("unit_test_submissions", cols, test_id=f"eq.{tid}"), key=lambda x: x["created_at"]):
        who = names_in(s.get("student_name"), list(no))
        if len(who) != 1:
            unknown += 1
            continue
        out[no[who[0]]] = s
    return out, unknown


def cmd_fetch(sb: Supa, d: Path, roster: list[dict], tids: list[str]) -> None:
    for tid in tids:
        items = sorted(sb.get("unit_test_items", ITEM_COLS, test_id=f"eq.{tid}"), key=lambda x: x["no"])
        if items:
            (d / f"{tid}_문항.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        f = d / f"{tid}_답안.json"
        cur = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
        subs, unknown = latest_by_no(sb, tid, roster, True)
        new, changed = [], []
        for n, s in sorted(subs.items()):
            old = cur.get(str(n))
            if old and old.get("submission_id") == s["id"]:
                continue
            (changed if old else new).append(n)
            cur[str(n)] = {"submission_id": s["id"], "created_at": s["created_at"], "answers": s.get("answers")}
        f.write_text(json.dumps(dict(sorted(cur.items(), key=lambda kv: int(kv[0]))), ensure_ascii=False, indent=1), encoding="utf-8")
        missing = sorted(set(r["no"] for r in roster) - {int(k) for k in cur})
        print(f"{tid}: 문항 {len(items)} · 답안 {len(cur)}명 · 새로 {new or '-'} · 다시 냄 {changed or '-'} · 미응시 {missing or '-'}"
              + (f" · 명단과 안 맞는 제출 {unknown}" if unknown else ""))


def cmd_status(sb: Supa, d: Path, roster: list[dict]) -> None:
    drafts = sorted(d.glob("*_채점초안.json"))
    if not drafts:
        print(f"채점 초안 없음: {d}")
        return
    todo = []
    for f in drafts:
        tid = f.name[: -len("_채점초안.json")]
        graded = {int(k) for k in json.loads(f.read_text(encoding="utf-8")).get("scores", {})}
        ans_f = d / f"{tid}_답안.json"
        have = json.loads(ans_f.read_text(encoding="utf-8")) if ans_f.is_file() else {}
        subs, _ = latest_by_no(sb, tid, roster, False)
        late = sorted(set(subs) - graded)
        redo = sorted(n for n in subs if n in graded and have.get(str(n), {}).get("submission_id") not in (None, subs[n]["id"]))
        mark = "⚠" if late or redo else "✅"
        print(f"{mark} {tid}: 채점 {len(graded)} · 제출 {len(subs)} · 채점 뒤 새로 냄 {late or '-'} · 다시 냄 {redo or '-'}")
        if late or redo:
            todo.append(tid)
    if todo:
        print("\n다음: python grading_answers.py fetch " + " ".join(todo) + "  → 채점 스크립트에 그 번호 판정 → 평가계획 manual → plan.py draft")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["fetch", "status"])
    ap.add_argument("tests", nargs="*")
    ap.add_argument("--term")
    ap.add_argument("--roster", type=Path)
    a = ap.parse_args()
    term = resolve_term(a.term)
    roster = load_roster(a.roster)
    if not roster:
        raise SystemExit("학생 명단을 찾지 못했습니다(--roster).")
    sb, d = Supa(), grading_dir(term)
    if a.cmd == "fetch":
        if not a.tests:
            raise SystemExit("시험 id 를 적어 주세요. 예: python grading_answers.py fetch math-3-2-5-perf")
        cmd_fetch(sb, d, roster, a.tests)
    else:
        cmd_status(sb, d, roster)


if __name__ == "__main__":
    main()
