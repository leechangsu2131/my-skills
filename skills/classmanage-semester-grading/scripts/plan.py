"""3·4단계 — 평가 계획과 성취수준 초안.

  python plan.py init  [--items <나이스_평가항목.json>] [--force]
      나이스 평가 항목마다 맞을 만한 수행평가지(CD)·단원평가(평가 요소)를 찾아 붙인 평가계획.json·평가계획.md 를 만든다.
      이미 있으면 교사·Claude 가 고친 칸(evidence, manual, keywords, materials, note)은 그대로 두고 새 항목만 더한다.
  python plan.py draft
      평가계획.json + evidence.json(collect.py) → 단계배정표.md (교사가 고쳐서 나이스에 넣는 파일), levels.json
  python plan.py show
      평가계획.md 만 다시 만든다.
  python plan.py roadmap [--deadline 2026-12-18]
      진행계획.md — 날짜 없이 '준비되는 대로' 하는 순서표: 준비 → 과목별 성취수준 → 과목별 평어 → 행발 → 창체 → 마무리. 학교_일정.md 가 있으면 뒤에 붙임.
  python plan.py brief [--subjects 국어 …]
      평어자료/<과목>.md — 과목별 평어 쓸 때 읽는 자료(평가 요소·단계 기준·학생별 단계·관찰 기록·1학기 평어).

평가계획.json 항목 하나(교사·Claude 가 고치는 칸에 ✎):
  {"subject": "수학", "area": "수와 연산", "code": "4수01-05", "standard": "[4수01-05] …",
   "levels": ["매우잘함","잘함","노력요함"],           ← 나이스의 단계 이름
   "materials": ["수학 2학기/…/3-2-2_…_수행 평가.hwp"], ✎ 이 항목을 평가한 수행평가지·채점 기준
   "evidence": [{"test": "math-3-2-2-basic1", "topics": ["…"]}],  ✎ 단원평가(평가 요소 빈 목록 = 시험 전체)
   "manual": {"학생 이름": "잘함"},                     ✎ 종이 수행평가 결과 등 교사가 정한 단계(가장 우선)
   "keywords": ["나눗셈"],                              ✎ 관찰 기록으로 추정할 때 고를 낱말(빈 목록 = 그 과목 기록 전체)
   "note": ""}
단계 정하는 순서: manual → 단원평가 득점률(설정 LEVEL_CUTS, 기본 90·70) → 관찰 기록 긍정/관찰필요 비율로 (추정) → 확인필요.
"""
from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path

from common import (parse_blocks, read_json, resolve_term, setting, shared_note, subject_in, term_label,
                    work_dir, write_json)

ASSESS_KINDS = ("수행평가", "과정중심평가", "서술형평가", "채점기준", "평가활동지", "평가자료", "단원평가", "협력학습평가")
EDITABLE = ("materials", "evidence", "manual", "keywords", "note", "skip", "html_test")
DEFAULT_LEVELS = ["매우잘함", "잘함", "노력요함"]


def norm(s: str) -> str:
    return re.sub(r"\s+", "", str(s or ""))


def bigrams(s: str) -> set:
    s = re.sub(r"\[[^\]]*\]|[^가-힣A-Za-z0-9]", "", s or "")
    return {s[i:i + 2] for i in range(len(s) - 1)}


def dice(a: str, b: str) -> float:
    x, y = bigrams(a), bigrams(b)
    return 2 * len(x & y) / (len(x) + len(y)) if x and y else 0.0


def cuts_for(n_levels: int) -> list[float]:
    if n_levels <= 3:
        return [float(x) for x in setting("LEVEL_CUTS", "90,70").split(",")][: max(n_levels - 1, 1)]
    return [float(x) for x in setting("LEVEL_CUTS_4", "90,80,60").split(",")][: n_levels - 1]


def level_from_rate(rate: float, levels: list[str], cuts: list[float] | None = None) -> str:
    """득점률 → 단계. cuts 는 항목별 경계(평가계획.json 항목의 "cuts": [85, 60]) — 없으면 설정 LEVEL_CUTS."""
    for cut, name in zip(cuts or cuts_for(len(levels)), levels):
        if rate >= cut:
            return name
    return levels[-1]


# ─────────────────────────── 단계배정표 읽기(나이스 입력용) ───────────────────────────
CODE = re.compile(r"\[\s*(\d[가-힣]+\d{2}-\d{2})(?:/\d{2})*\s*\]")


def parse_level_tables(text: str) -> list[dict]:
    """'## 과목' 아래 표: | 번호 | 학생 | [4수01-05] … | … |  칸 값: 잘함 / 잘함(추정) / 확인필요 / 미응시.
    1학기 표(번호 칸 없음, '2단원: 성실 [4도01-03]' 머리)도 읽는다. 코드가 없는 열은 건너뛴다."""
    out, subject, header = [], "", None
    for line in text.splitlines():
        h = re.match(r"^##\s+(.+?)\s*$", line)
        if h:
            subject, header = re.sub(r"\s*\(.*\)$", "", h.group(1)).strip(), None
            continue
        if not line.strip().startswith("|"):
            header = None if not line.strip() else header
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", c) for c in cells if c):
            continue
        if header is None:
            if any(CODE.search(c) for c in cells):
                header = cells
            continue
        name_i = next((i for i, c in enumerate(header) if c in ("학생", "성명", "이름")), None)
        if name_i is None or len(cells) < len(header):
            continue
        name = re.sub(r"\(.*?\)", "", cells[name_i]).strip()
        for i, col in enumerate(header):
            m = CODE.search(col)
            if not m or not name:
                continue
            raw = cells[i]
            out.append({"subject": subject, "code": m.group(1), "student": name, "raw": raw,
                        "level": norm(re.sub(r"\(.*?\)", "", raw).replace("*", "")),
                        "inferred": "추정" in raw})
    return out


# ─────────────────────────── init ───────────────────────────
def material_texts(paths: list[str], root: Path) -> dict[str, str]:
    """수행평가지 앞부분 글(성취기준 코드·평가 과제 찾기용). olefile 이 없으면 hwp 는 건너뜀. 결과는 캐시."""
    from find_materials import extract_text
    from common import SKILL, data_dir
    cache_p = data_dir(SKILL) / "cd_text_cache.json"
    cache = read_json(cache_p, {}) or {}
    out, changed = {}, False
    for rel in paths:
        if rel in cache:
            out[rel] = cache[rel]
            continue
        try:
            txt = extract_text(root / rel)[:1500]
        except (SystemExit, Exception):
            continue
        cache[rel] = out[rel] = txt
        changed = True
    if changed:
        write_json(cache_p, cache)
    return out


def suggest(item: dict, term: str, idx: dict | None, texts: dict, ev: dict) -> dict:
    """수행평가지·단원평가 추천. 학교 평가계획의 단원 번호·단원 이름·평가 요소가 있으면 그것으로 맞춘다."""
    from find_materials import classify
    sem = int(term.split("-")[1])
    what = " ".join(x for x in (item.get("element", ""), item["standard"]) if x)
    unit_name = re.sub(r"^\s*\d+\s*[.]\s*", "", item.get("unit") or "")
    unit_no = item.get("unit_no")
    mats = []
    if idx:
        cand = [f for f in idx["files"] if f["subject"] == item["subject"] and f["semester"] in (sem, None)
                and f["kind"] in ASSESS_KINDS]
        exact = [f["path"] for f in cand if item["code"] and item["code"] in texts.get(f["path"], "")]
        scored = []
        for f in cand:
            head = texts.get(f["path"], "")[:500]
            if not head and unit_no is None:
                continue
            score = dice(what, head)
            title = head.split("\n", 1)[0][:30]
            if unit_name and dice(unit_name, title) >= 0.4:   # 평가지 첫 줄의 단원 이름(계획과 교과서의 단원 번호가 다를 때 대비)
                score += 0.3
            elif unit_no is not None and str(f["unit"]) == str(unit_no):
                score += 0.15
            if f["kind"] in ("수행평가", "과정중심평가", "평가활동지", "채점기준"):
                score += 0.05
            scored.append((score, f["path"]))
        scored.sort(reverse=True)
        mats = exact[:4] or [p for sc, p in scored[:3] if sc >= 0.2]
    mat_units = {str(classify(mats[0])["unit"])} if mats else set()  # 가장 잘 맞는 평가지의 단원
    evid = []
    for tid, t in (ev or {}).get("tests", {}).items():
        if t["subject"] != item["subject"] or t["semester"] not in (sem, None):
            continue
        tops = [tp for tp in t["topics"] if tp and dice(what, tp) >= 0.2]
        near = max((dice(what + " " + unit_name, tp) for tp in t["topics"] if tp), default=0)
        if tops:
            evid.append({"test": tid, "topics": tops})
        elif str(t["unit"]) in mat_units and near >= 0.05:  # 같은 단원의 단원평가 → 시험 전체
            evid.append({"test": tid, "topics": []})
    return {"materials": mats, "evidence": evid}


def base_items(out: Path, items_arg: str | None) -> tuple[list[dict], list[str]]:
    """학교 평가계획 + 나이스 평가 항목을 성취기준 코드로 합친다. 둘 중 하나만 있어도 된다."""
    school = read_json(out / "학교_평가계획.json", {}) or {}
    neis = read_json(Path(items_arg) if items_arg else out / "나이스_평가항목.json", {}) or {}
    notes, merged = [], {}
    for it in school.get("items", []):
        merged[it["code"]] = {
            "subject": it["subject"], "area": it.get("area", ""), "code": it["code"], "standard": it["standard"],
            "when": it.get("when", ""), "unit": it.get("unit", ""), "unit_no": it.get("unit_no"),
            "element": it.get("element", ""), "method": it.get("method", ""),
            "levels": [norm(c["name"]) for c in it.get("criteria", [])] or DEFAULT_LEVELS,
            "level_texts": {norm(c["name"]): c["text"] for c in it.get("criteria", [])}, "in_neis": None}
    for it in neis.get("items", []):
        code = it["code"]
        lv = [norm(l["name"]) for l in it.get("levels", [])]
        cur = merged.setdefault(code, {"subject": it["subject"], "area": it["area"], "code": code, "standard": it["standard"],
                                       "when": "", "unit": "", "unit_no": None, "element": "", "method": "",
                                       "levels": lv or DEFAULT_LEVELS, "level_texts": {}})
        cur["in_neis"] = True
        cur["neis_filled"] = f"{it.get('filled', 0)}/{it.get('students', 0)}"
        if lv:
            cur["levels"] = lv  # 나이스 단계 이름이 기준
            cur["level_texts"].update({norm(l["name"]): l["text"] for l in it["levels"] if l.get("text")})
    if neis.get("items"):
        for v in merged.values():
            if v.get("in_neis") is None:
                v["in_neis"] = False
        missing = [c for c, v in merged.items() if v["in_neis"] is False]
        if missing:
            notes.append(f"학교 평가계획에는 있는데 나이스에 없는 성취기준: {missing}")
    if not merged:
        raise SystemExit("평가 항목이 없습니다. 둘 중 하나를 먼저 해 주세요:\n"
                         "  python eval_plan.py \"<학교 과정중심 평가 계획>.hwpx\"     (학교 평가계획 읽기)\n"
                         "  python neis_grading.py items                              (나이스 성취기준별 평가 화면 읽기)")
    src = ("학교 평가계획" + (" + 나이스" if neis.get("items") else "")) if school.get("items") else "나이스"
    notes.insert(0, f"항목 출처: {src}")
    return list(merged.values()), notes


def cmd_init(args, term):
    out = work_dir(term)
    src_items, notes = base_items(out, args.items)
    for n in notes:
        print(f"[항목] {n}")
    ev = read_json(out / "evidence.json", {})
    idx, texts = None, {}
    try:
        from find_materials import default_root, load_index
        root = default_root()
        idx = load_index(root)
        sem = int(term.split("-")[1])
        subjects = {i["subject"] for i in src_items}
        paths = [f["path"] for f in idx["files"] if f["subject"] in subjects and f["semester"] in (sem, None)
                 and f["kind"] in ASSESS_KINDS and f["ext"] in (".hwp", ".hwpx", ".pdf")]
        texts = material_texts(paths, root)
        print(f"[자료] CD 평가 파일 {len(paths)}개 중 글을 읽은 것 {len(texts)}개"
              + ("" if len(texts) == len(paths) else " (hwp 를 읽으려면 python -m pip install olefile)"))
    except SystemExit as e:
        print(f"[자료] CD 목록을 쓰지 못함: {e}")
    specialist = [x.strip() for x in (setting("SPECIALIST_SUBJECTS", "영어,과학,체육") or "").split(",") if x.strip()]
    if specialist:
        print(f"[항목] 전담 과목으로 보고 건너뛸 과목: {', '.join(specialist)} (설정 CLASSMANAGE_SEMESTER_GRADING__SPECIALIST_SUBJECTS, 항목별로는 skip)")
    plan_p = out / "평가계획.json"
    old = {i["code"] or i["standard"]: i for i in (read_json(plan_p, {}) or {}).get("items", [])}
    items = []
    for base in src_items:
        key = base["code"] or base["standard"]
        if key in old and not args.force:
            base.update({k: old[key].get(k) for k in EDITABLE})
        else:
            base.update({**suggest(base, term, idx, texts, ev), "manual": {}, "keywords": [], "note": "",
                         "skip": base["subject"] in specialist})
        items.append(base)
    write_json(plan_p, {"term": term, "items": items})
    write_plan_md(term, items)
    n_mat = sum(1 for i in items if i["materials"])
    n_ev = sum(1 for i in items if i["evidence"])
    print(f"[완료] 항목 {len(items)}개 — 수행평가지 붙은 것 {n_mat}개, 단원평가 붙은 것 {n_ev}개 → {plan_p}")
    print("  다음: 평가계획.md 를 보고 맞지 않는 연결을 평가계획.json 에서 고친 뒤  python plan.py draft")


def write_plan_md(term: str, items: list[dict]):
    ev = read_json(work_dir(term) / "evidence.json", {}) or {}
    sem = int(term.split("-")[1])
    L = [f"# {term_label(term)} 평가 계획(평가 항목 ↔ 근거)", "",
         "> 평가계획.json 을 고친 뒤 `python plan.py show` 로 이 화면을 다시 만든다. 연결은 자동 추천이므로 반드시 확인.", ""]
    for subj in dict.fromkeys(i["subject"] for i in items):
        L += [f"## {subj}", ""]
        for i in (x for x in items if x["subject"] == subj):
            if i.get("skip"):
                L += [f"### {i['standard']}", "- (건너뜀: 전담 과목이거나 skip=true — 담임이 평가하면 평가계획.json 에서 skip 을 false 로)", ""]
                continue
            L += [f"### {i['standard']}", f"- 영역: {i['area']} · 단계: {' / '.join(i['levels'])}"
                  + ("" if i.get("in_neis") is None else " · 나이스: " + (f"있음(입력 {i.get('neis_filled')})" if i["in_neis"] else "**없음**"))]
            if i.get("when") or i.get("element"):
                L.append(f"- 시기: {i.get('when', '')} · 단원: {i.get('unit', '')} · 평가 요소: {i.get('element', '')}")
            L += [f"  - {k}: {v}" for k, v in (i.get("level_texts") or {}).items()]
            L += [f"- 수행평가지: {m}" for m in i["materials"]] or ["- 수행평가지: (못 찾음 — CD·출판사 사이트에서 찾아 materials 에 적기)"]
            L += [f"- 단원평가: {e['test']} — {', '.join(e['topics']) or '시험 전체'}" for e in i["evidence"]]
            used = {e["test"] for e in i["evidence"]}
            cands = [f"{tid}(제출 {t['submitted']})" for tid, t in sorted(ev.get("tests", {}).items())
                     if t["subject"] == subj and t["semester"] in (sem, None) and tid not in used]
            if cands:
                L.append(f"- 붙일 수 있는 다른 단원평가: {', '.join(cands)}")
            if i["manual"]:
                L.append(f"- 교사가 정한 단계: {len(i['manual'])}명")
            if i["keywords"]:
                L.append(f"- 관찰 기록 낱말: {', '.join(i['keywords'])}")
            if i.get("html_test"):
                L.append(f"- HTML 평가: `{i['html_test']}`" + ("" if i["html_test"] in ev.get("tests", {}) else " (아직 없음 — `assess_pack.py` 꾸러미로 만들기)"))
            if i.get("note"):
                L.append(f"- 메모: {i['note']}")
            L.append("")
    (work_dir(term) / "평가계획.md").write_text("\n".join(L), encoding="utf-8")


# ─────────────────────────── draft ───────────────────────────
def estimate(recs: list[dict], levels: list[str]) -> tuple[str | None, str]:
    if len(recs) < int(setting("MIN_RECORDS", "2")):
        return None, f"관찰 기록 {len(recs)}건(추정하기에 적음)"
    pos = sum("긍정" in r["tone"] for r in recs)
    neg = sum("관찰" in r["tone"] for r in recs)
    ratio = (pos - neg) / len(recs)
    lv = levels[0] if ratio >= 0.5 else levels[-1] if ratio <= -0.3 else levels[1 if len(levels) > 2 else 0]
    return lv, f"관찰 {len(recs)}건(긍정 {pos}·관찰필요 {neg})"


def decide(item: dict, name: str, ev: dict) -> dict:
    levels = item["levels"] or DEFAULT_LEVELS
    if name in (item.get("manual") or {}):
        return {"level": norm(item["manual"][name]), "kind": "교사", "basis": "교사가 정함"}
    # 채점자가 평가 요소별 단계를 적어 둔 경우(unit_test_topic_results.level·level_override)는 그 단계를 쓴다
    named = []
    for e in item.get("evidence") or []:
        res = ev["test_results"].get(name, {}).get(e["test"])
        if res and res.get("graded"):
            for t in (e.get("topics") or list(res["topics"])):
                v = res["topics"].get(t) or {}
                if v.get("from_results") and norm(v.get("level", "")) in levels:
                    named.append((norm(v["level"]), e["test"], v.get("teacher_set")))
    if named:
        order = {lv: k for k, lv in enumerate(levels)}
        pick = sorted(named, key=lambda x: order[x[0]])[len(named) // 2]  # 여러 요소면 가운데(같으면 낮은 쪽)
        return {"level": pick[0], "kind": "교사" if any(x[2] for x in named) else "측정",
                "basis": f"{pick[1]} 평가 요소별 단계({'교사 수정' if any(x[2] for x in named) else '채점'})"}
    sc = pt = 0.0
    used = []
    for e in item.get("evidence") or []:
        res = ev["test_results"].get(name, {}).get(e["test"])
        if not res or not res.get("graded"):
            continue
        tops = e.get("topics") or list(res["topics"])
        for t in tops:
            v = res["topics"].get(t)
            if v:
                sc, pt = sc + v["score"], pt + v["points"]
        used.append(e["test"])
    if pt:
        rate = sc / pt * 100
        cuts = item.get("cuts")
        return {"level": level_from_rate(rate, levels, cuts), "kind": "측정",
                "basis": f"{', '.join(used)} {sc:g}/{pt:g}({rate:.0f}%)" + (f" · 경계 {cuts}" if cuts else "")}
    recs = [r for r in ev["records"].get(name, []) if r["subject"] == item["subject"]]
    kws = item.get("keywords") or []
    if kws:
        recs = [r for r in recs if any(k in r["text"] or k in r["title"] for k in kws)]
    # 여러 학생 이름이 적힌 기록은 누구의 행동인지 알 수 없어 추정에서 뺀다(ISSUE-005)
    own = [r for r in recs if not r.get("shared")]
    lv, why = estimate(own, levels)
    if len(own) < len(recs):
        why += f" · 여러 학생 함께 {len(recs) - len(own)}건은 뺌"
    if lv:
        return {"level": lv, "kind": "추정", "basis": why}
    missed = [e["test"] for e in item.get("evidence") or [] if e["test"] not in ev["test_results"].get(name, {})]
    return {"level": "확인필요", "kind": "없음", "basis": ("단원평가 미제출: " + ", ".join(missed)) if missed else why}


def cmd_draft(args, term):
    out = work_dir(term)
    plan = read_json(out / "평가계획.json")
    ev = read_json(out / "evidence.json")
    if not plan:
        raise SystemExit("평가계획.json 이 없습니다 — python plan.py init")
    if not ev:
        raise SystemExit("evidence.json 이 없습니다 — python collect.py")
    roster = ev["roster"]
    rows, stats = [], defaultdict(int)
    # 교사가 단계배정표.md 에서 직접 고친 칸은 지키기: 지난 초안 값(levels.json)과 지금 파일 값이 다르면 교사 값
    kept = {}
    md_p, prev = out / "단계배정표.md", read_json(out / "levels.json", []) or []
    if md_p.exists() and prev:
        was = {(r["subject"], r["code"], r["student"]): r for r in prev}
        for r in parse_level_tables(md_p.read_text(encoding="utf-8")):
            k = (r["subject"], r["code"], r["student"])
            if k not in was:
                continue
            before = was[k]
            shown = norm(before["level"]) + ("(추정)" if before.get("kind") == "추정" else "")
            edited_now = norm(r["raw"]) != shown
            edited_before = before.get("kind") == "교사" and str(before.get("basis", "")).startswith("단계배정표.md")
            if edited_now or edited_before:
                kept[k] = r["level"]
    L = [f"# {term_label(term)} 성취기준별 단계 배정표(초안)", "",
         "> 칸 값: 측정값은 그대로, `(추정)` 은 관찰 기록 비율로 짐작한 것, `확인필요` 는 근거가 없어 교사가 정할 칸.",
         "> 이 파일을 고친 뒤 나이스에 넣는다: `python neis_grading.py levels --in 단계배정표.md` (미리보기) → `--apply --confirm APPLY_NEIS`.",
         "> 미응시는 `미응시` 라고 적으면 나이스 칸을 비워 둔다.", ""]
    basis_lines = []
    active = [i for i in plan["items"] if not i.get("skip")]
    for subj in dict.fromkeys(i["subject"] for i in active):
        its = [i for i in active if i["subject"] == subj]
        L += [f"## {subj}", "", "| 번호 | 학생 | " + " | ".join(f"[{i['code']}] {short(i['standard'])}" for i in its) + " |",
              "|---|---|" + "---|" * len(its)]
        for s in roster:
            cells = []
            for i in its:
                k = (subj, i["code"], s["name"])
                d = {"level": kept[k], "kind": "교사", "basis": "단계배정표.md 에서 교사가 고침"} if k in kept else decide(i, s["name"], ev)
                stats[d["kind"]] += 1
                cells.append(d["level"] + ("(추정)" if d["kind"] == "추정" else ""))
                rows.append({"subject": subj, "code": i["code"], "no": s["no"], "student": s["name"], **d})
            L.append(f"| {s['no']} | {s['name']} | " + " | ".join(cells) + " |")
        L.append("")
        for i in its:
            basis_lines.append(f"### {subj} [{i['code']}]")
            basis_lines += [f"- {r['no']}번 {r['level']} — {r['kind']}: {r['basis']}" for r in rows
                            if r["subject"] == subj and r["code"] == i["code"]]
            basis_lines.append("")
    L += ["---", "", "## 근거(참고 — 나이스로 가지 않음)", ""] + basis_lines
    (out / "단계배정표.md").write_text("\n".join(L), encoding="utf-8")
    write_json(out / "levels.json", rows)
    if kept:
        print(f"[보존] 교사가 단계배정표.md 에서 고친 칸 {len(kept)}개는 그대로 둠")
    print(f"[완료] {out / '단계배정표.md'} — 교사 {stats['교사']}·측정 {stats['측정']}·추정 {stats['추정']}·확인필요 {stats['없음']}칸")


def cmd_brief(args, term):
    """과목별 평어 작성 자료: 평가 항목·단계 기준 + 학생별 단계·단원평가·관찰 기록·1학기 평어."""
    out = work_dir(term)
    plan = read_json(out / "평가계획.json")
    ev = read_json(out / "evidence.json")
    levels = read_json(out / "levels.json", []) or []
    if not plan or not ev:
        raise SystemExit("평가계획.json·evidence.json 이 필요합니다 — collect.py, plan.py init, plan.py draft 순서로")
    lv = {(r["subject"], r["code"], r["student"]): r for r in levels}
    folder = out / "평어자료"
    folder.mkdir(exist_ok=True)
    active = [i for i in plan["items"] if not i.get("skip")]
    subjects = [x for x in dict.fromkeys(i["subject"] for i in active) if not args.subjects or x in args.subjects]
    for subj in subjects:
        its = [i for i in active if i["subject"] == subj]
        L = [f"# {term_label(term)} {subj} 평어 작성 자료", "",
             "> 교과학습발달상황(학기말 종합의견) 초안을 쓸 때 읽는다. 단계는 단계배정표.md 기준, 문장은 아래 '단계 기준'을 학생의 실제 모습으로 구체화한다.",
             "> 결과는 `초안/교과평어.md` 의 `## " + subj + "` 아래 `**번호. 이름**` 묶음으로 쓴다.", "", "## 평가 항목", ""]
        for i in its:
            L += [f"### {i['standard']}", f"- 시기·단원: {i.get('when', '')} {i.get('unit', '')} · 평가 요소: {i.get('element', '')}"]
            L += [f"- {k}: {v}" for k, v in (i.get("level_texts") or {}).items()] + [""]
        L += ["## 학생별", ""]
        for st in ev["roster"]:
            name = st["name"]
            L.append(f"### {st['no']}. {name}")
            for i in its:
                r = lv.get((subj, i["code"], name))
                if r:
                    L.append(f"- [{i['code']}] {r['level']}{'(추정)' if r['kind'] == '추정' else ''} — {r['basis']}")
            for tid, res in sorted(ev["test_results"].get(name, {}).items()):
                if ev["tests"].get(tid, {}).get("subject") == subj and res.get("graded"):
                    weak = [t for t, v in res["topics"].items() if v.get("rate") is not None and v["rate"] < 70]
                    L.append(f"- 단원평가 {tid}: {res['score']:g}/{res['points']:g}" + (f" · 약한 요소: {', '.join(weak)}" if weak else ""))
            recs = [r for r in ev["records"].get(name, []) if r["subject"] == subj]
            L += [f"- 관찰 {r['date']} [{r['tone']}] {r['text']}{shared_note(r)}" for r in recs]
            obs = [o for o in ev["observations"].get(name, []) if o["subject"] == subj]
            L += [f"- 발표 메모 {o['date']}: {o['text']}" for o in obs]
            prev = ev.get("previous", {}).get("students", {}).get(name, {}).get(f"평어_{subj}")
            if prev:
                L.append(f"- 1학기 평어: {prev}")
            L.append("")
        (folder / f"{subj}.md").write_text("\n".join(L), encoding="utf-8")
    print(f"[완료] {folder} — {', '.join(subjects)}")


def when_date(when: str, term: str):
    """'10월 4주' → 그 주의 대략 첫날(date). 주가 없으면 그 달 1일. 못 읽으면 None."""
    from datetime import date
    m = re.search(r"(\d{1,2})\s*월\s*(?:(\d)\s*주)?", when or "")
    if not m:
        return None
    year, sem = int(term.split("-")[0]), term.split("-")[1]
    month = int(m.group(1))
    if sem == "2" and month <= 2:
        year += 1
    week = int(m.group(2) or 1)
    return date(year, month, min(1 + (week - 1) * 7, 28))


def prep_marks(out: Path) -> dict:
    """'0. 준비' 칸 체크: 파일로 알 수 있는 것은 스스로 표시(다시 만들어도 체크가 남게)."""
    backups = out / "나이스_백업"
    read_all = all(any(backups.glob(f"*_read_{k}.json")) for k in ("comments", "behavior", "creative")) if backups.is_dir() else False
    sched = out / "학교_일정.md"
    hours = sched.is_file() and bool(re.search(r"^- \[x\].*편차 ?0", sched.read_text(encoding="utf-8"), re.M))
    from datetime import date
    mark = lambda b: "x" if b else " "
    # 출결: neis_grading.py attendance 가 만든 출결_대조.md — '넣을 날: 0일' 이면 입력 끝, 지난 달까지 월 마감 ✅ 면 마감 끝
    att = out / "출결_대조.md"
    att_txt = att.read_text(encoding="utf-8") if att.is_file() else ""
    entered = bool(re.search(r"넣을 날: 0일", att_txt))
    this_month = date.today().strftime("%Y.%m")
    past = re.findall(r"^\| (\d{4}\.\d{2}) \|[^|]*\|[^|]*\| (✅|❌) \|", att_txt, re.M)
    closed = bool(past) and all(ok == "✅" for ym, ok in past if ym < this_month)
    return {"hours": mark(hours), "items": mark((out / "나이스_평가항목.json").is_file()), "read": mark(read_all),
            "att": mark(entered), "att_close": mark(closed), "att_seen": bool(att_txt)}


def text_marks(out: Path) -> dict:
    """글(평어·행발·창체) 칸 체크: 나이스 백업(`*_comments_<과목>`·`*_behavior_*`·`*_creative_*`, --apply 가 저장 직전 남김)이 있고
    초안의 그 글이 모두 [확인]이면 저장 끝으로 본다. 2026-12-16: 순서표가 성취수준 저장만 표시해서 다 끝난 평어·행발·창체가
    [ ] 로 남아, 이어서 할 때마다 '남은 일'을 잘못 읽게 만들었음."""
    bk = out / "나이스_백업"
    names = [f.name for f in bk.glob("*.json")] if bk.is_dir() else []
    def last(pat):
        hits = sorted(n[:13] for n in names if re.match(r"\d{8}_\d{6}_" + pat, n))
        return f"{hits[-1][4:6]}-{hits[-1][6:8]}" if hits else ""
    def blocks(fname):
        f = out / "초안" / fname
        return parse_blocks(f.read_text(encoding="utf-8"), keep_lines=True) if f.is_file() else []
    com = defaultdict(list)
    for b in blocks("교과평어.md"):
        com[subject_in(b["section"], b["path"]) or ""].append(b)
    def mark(saved_on, bs):
        if not saved_on:
            return " ", ""
        todo = sum(1 for b in bs if not b.get("confirmed") and not b.get("keep"))
        return ("x", f" — **나이스 저장함**(백업 {saved_on})") if not todo else (" ", f" — 저장 {saved_on}, 확인 전 {todo}개 남음")
    res = {"comments": {s: mark(last(f"comments_{s}"), bs) for s, bs in com.items() if s}}
    res["behavior"] = mark(last("behavior_"), blocks("행동특성.md"))
    res["creative"] = mark(last("creative_"), blocks("창체.md"))
    res["cumulative"] = mark(last("cumulative"), blocks("누가기록.md"))
    return res


def cmd_roadmap(args, term):
    """진행 순서표: 날짜를 정하지 않고 '지금 할 수 있는 것부터' 단계별로 늘어놓는다. 마감은 참고로만 적는다."""
    from datetime import date
    out = work_dir(term)
    plan = read_json(out / "평가계획.json")
    if not plan:
        raise SystemExit("평가계획.json 이 없습니다 — eval_plan.py 와 plan.py init 먼저")
    levels = read_json(out / "levels.json", []) or []
    ev = read_json(out / "evidence.json", {}) or {}
    n = len(ev.get("roster", []))
    today = date.fromisoformat(args.start) if args.start else date.today()
    cnt = defaultdict(lambda: defaultdict(int))
    for r in levels:
        cnt[(r["subject"], r["code"])][r["kind"]] += 1
    active = [i for i in plan["items"] if not i.get("skip")]
    rows = []
    for i in active:
        dd = when_date(i.get("when", ""), term)
        c = cnt[(i["subject"], i["code"])]
        done = dd is None or dd <= today
        state = "평가 전" if not done else "근거 있음" if c["측정"] + c["교사"] >= n * 0.8 else "결과 입력 필요"
        rows.append({**i, "_date": dd, "_done": done, "_state": state, "_c": c})
    ready = lambda s: -sum(r["_c"]["측정"] + r["_c"]["교사"] for r in rows if r["subject"] == s)
    order = sorted({r["subject"] for r in rows}, key=lambda s: (ready(s), s))
    prep = prep_marks(out)
    # 나이스에 저장한 성취기준: --apply 가 저장 직전 남기는 백업 `*_levels_<과목>_<코드>[_retry].json` 기준
    # (neis_grading 은 저장 뒤 재조회로 확인하고 실패면 ❌ 로 알리므로, 백업이 있으면 저장한 것으로 본다)
    bk = out / "나이스_백업"
    saved = set()
    if bk.is_dir():
        for f in bk.glob("*_levels_*.json"):
            m = re.match(r"\d{8}_\d{6}_levels_(.+?)_([^_]+?)(?:_retry)?\.json$", f.name)
            if m:
                saved.add((m.group(1), m.group(2).replace("[", "").replace("]", "")))
    is_saved = lambda r: (r["subject"], r["code"].replace("[", "").replace("]", "")) in saved

    L = [f"# {term_label(term)} 학기말 성적처리 진행 순서표", "",
         "> 날짜를 정하지 않는다 — **준비되는 대로 바로** 한다. 위에서부터, 막히면(결과지가 아직 없음 등) 다음 것을 먼저.",
         "> 2·3·4단계는 서로 기다리지 않는다: 과목 하나의 성취수준이 끝나면 그 과목 평어로, 틈나면 행발·창체를 해도 된다.",
         "> 글(평어·행발·창체)은 **확인 절차**를 거친다: Claude 초안 → `python check.py review` 확인표 → 선생님이 근거와 대조해 고치고 `[확인]` 표시 → [확인] 글만 나이스 입력. AI 글을 확인 없이 그대로 넣지 않는다.",
         (f"> 입력 마감: **{args.deadline}** (참고). " if args.deadline else "> ") + f"상태는 {today.isoformat()} 기준 — 다시 만들기: `python plan.py roadmap`.", "",
         "## 0. 준비 (지금 바로)", "",
         # 교사 2026-12-07: "나이스에 출결처리는 제일 먼저 해야 할 일" — 학생부 출결상황·통지표·종합일람표가 여기서 나온다.
         # 2026-2 에 순서표 맨 끝(마무리)에 두었다가 2학기 결석신고서·체험학습 39건이 일일출결에 하나도 안 들어간 것을 늦게 봄.
         f"- [{prep['att']}] **출결 먼저** — `python neis_grading.py attendance` → `출결_대조.md`(결석신고서·체험학습 vs 일일출결, 월 마감 상태)"
         f"{'' if prep['att_seen'] else ' ← 아직 안 봄'} → 선생님 확인 뒤 `--apply --confirm APPLY_NEIS`(빈 칸만) → 신청서 없는 결석·지각·조퇴·결과는 선생님이 화면에서 → {{비고등록}} 사유",
         f"- [{prep['att_close']}] 지난 달까지 출결 **월 마감**([출결관리] {{마감}}, 결재) — 마감 뒤 고칠 일이 생기면 마감 상신 취소 후 재상신",
         f"- [{prep['hours']}] 나이스 [교육과정]-[시간표관리]-[학급시간표관리] 2학기 **시수 편차 0** 확인(성적 처리 전 먼저 — 시수표 `dsHcntList` 의 '편차' 줄; 확인하면 `학교_일정.md` 에 `- [x] … 편차 0` 으로 적기)",
         f"- [{prep['items']}] 나이스 교과평가(성취기준별 평가) 화면 열고 `python neis_grading.py items` → `python plan.py init`(학교 평가계획과 나이스 항목 대조)",
         f"- [{prep['read']}] `python neis_grading.py read comments` · `read behavior` · `read creative` — 지금 나이스 글(1학기분) 받아 두기",
         "- [ ] 전담 과목·전입생 확인(전입일 이전 평가는 '전입으로 인한 미실시', 이전 학교 자료 가져오기)",
         "- [ ] 채점 안 된 홈페이지 단원평가 정리 → `python collect.py`, 종이 수행평가 결과지 과목별로 모으기", "",
         "## 1. 교과평가(성취수준) — 과목 하나씩, 근거가 많은 과목부터", "",
         "과목마다: 평가지·채점 기준 확인(`평가계획.md`) → 결과를 `단계배정표.md` 에(교사가 정한 칸은 다시 만들어도 지켜짐) → `python plan.py draft` "
         "→ `python neis_grading.py levels --in 단계배정표.md --subjects <과목>` 미리보기 → 확인 후 `--apply --confirm APPLY_NEIS`", ""]
    for subj in order:
        its = [r for r in rows if r["subject"] == subj]
        now = [r for r in its if r["_done"]]
        later = [r for r in its if not r["_done"]]
        L.append(f"- [{'x' if its and all(is_saved(r) for r in its) else ' '}] **{subj}**")
        for r in now:
            c = r["_c"]
            if is_saved(r):
                L.append(f"  - [x] [{r['code']}] {r.get('element') or short(r['standard'])} — **나이스 저장함**(백업 기준, 측정·교사 {c['측정'] + c['교사']})")
                continue
            L.append(f"  - [ ] [{r['code']}] {r.get('element') or short(r['standard'])} — {r['_state']} "
                     f"(측정·교사 {c['측정'] + c['교사']} · 추정 {c['추정']} · 확인필요 {c['없음']}) · 평가지 {'있음' if r.get('materials') else '찾아야 함'}")
        for r in later:
            L.append(f"  - [ ] [{r['code']}] {r.get('element') or short(r['standard'])} — **{r.get('when', '')} 평가 끝나는 대로**")
    L += ["", "## 2. 교과 평어(학기말종합의견) — 성취수준이 끝난 과목부터 바로", "",
          "과목마다: `python plan.py brief --subjects <과목>` → Claude 초안(과목당 1~2문장)을 `초안/교과평어.md` 에 → `python check.py review 초안\\교과평어.md` 확인표 "
          "→ 선생님 확인·수정 후 머리 줄에 `[확인]` → `python neis_grading.py comments --in 초안\\교과평어.md --subjects <과목>` 미리보기 → 입력", ""]
    tm = text_marks(out)
    L += [f"- [{tm['comments'].get(subj, (' ', ''))[0]}] {subj}{tm['comments'].get(subj, (' ', ''))[1]}" for subj in order]
    # 학교 안내(학교_일정.md)에 따라 행발·창체 분량이 달라진다 — 예: 2026-2 구두 안내 '창체는 1학기와 같아도 됨',
    # '행발은 1학기 글을 고치거나 한두 문장 덧붙이기'. 그 문구가 학교_일정.md 에 있으면 그대로 따른다.
    rules = (out / "학교_일정.md").read_text(encoding="utf-8") if (out / "학교_일정.md").exists() else ""
    creative_keep = "1학기와 같아도 됨" in rules
    behavior_light = "한두 문장" in rules
    behavior_line = ("1학기 나이스 글을 고치거나 **2학기 모습 한두 문장을 덧붙인** 학년 전체 글(학교 안내 — `학교_일정.md`). 같은 확인 절차."
                     if behavior_light else
                     "1학기 나이스 글(`read behavior`)을 바탕으로 2학기 모습을 더한 **학년 전체 글**(학습·생활태도·인성). 같은 확인 절차.")
    creative_line = ("- [ ] **1학기 글 그대로 둠**(학교 안내 — `학교_일정.md`) — 나이스에 1학기 글이 들어 있는지만 `read creative` 로 확인, "
                     "2학기 임원 문구가 필요한지 확인, 전입생은 이전 학교 창체 확인"
                     if creative_keep else
                     "- [ ] 자율·자치(임원: '2학기 학급 회장(2026.08.25.-2027.02.28.)으로서~') + 진로, 1학기 글에 이어 쓴 전체 글 → 확인표 → [확인] → 입력")
    L += ["- [ ] 전 과목 평어 입력 뒤 [교과학습발달상황] {일괄저장} — `python neis_grading.py bulk` (2학기는 '2학기'만 체크) — 해야 학생부에 반영", "",
          "## 3. 행동특성 및 종합의견 — 언제든(성취수준과 무관)", "",
          behavior_line, "",
          f"- [{tm['behavior'][0]}] 초안 → 확인표 → [확인] → 점검 → 미리보기 → 입력{tm['behavior'][1]}",
          # 2026-12-16: 학기말에 선생님이 "누가기록을 해야 하는 것도 필요한데" — 순서표에 없어서 빠질 뻔함
          f"- [{tm['cumulative'][0]}] **누가기록**(행발 문장을 받쳐 주는 날짜별 관찰, 있었던 생활지도 포함) → `초안/누가기록.md` → `neis_grading.py cumulative --in …`{tm['cumulative'][1]}", "",
          "## 4. 창의적 체험활동 — 언제든", "",
          creative_line.replace("- [ ]", f"- [{tm['creative'][0]}]", 1) + tm["creative"][1],
          "- [ ] 동아리 하위 봉사활동 일괄등록 확인",
          # 2026-12-23: '가져오기 확인' 한 줄뿐이라 2학기 스포츠클럽 활동이 0건인 것을 늦게 봄 — 선생님 "학기말 성적처리 업무에 필요한 거니"
          "- [ ] **학교스포츠클럽**: 전입생 회원 추가 → 이번 학기 활동 등록(계획서 요일, 실제 한 날짜는 선생님 확인, 결석생 제외) → 학생별 합계(연 17시간 = 20분 34회) → 창체 {스포츠클럽정보가져오기}(클럽명만 들어감, 시간 없음이 정상)", "",
          "## 5. 마무리 — 1~4가 끝나면", "",
          "- [ ] 출결 특기사항(기타결석은 1일이라도 사유, 개근은 학생부 반영 때 자동) · 12월·1월 월 마감, 2/28 마감 뒤 총 수업일수 확인",
          "- [ ] [학생부]-[자료반영](전체) → [자료검증](모든 항목) → '확인필요' 고치기 → 맞춤법 검사(창체·성취수준및특기사항·행동특성)",
          "- [ ] `python neis_grading.py read …` 로 최종 내려받아 초안과 대조, `python check.py` 전체 점검", ""]
    extra = out / "학교_일정.md"
    if extra.exists():
        L += ["---", "", extra.read_text(encoding="utf-8")]
    (out / "진행계획.md").write_text("\n".join(L), encoding="utf-8")
    print(f"[완료] {out / '진행계획.md'} — 항목 {len(rows)}개(지금 할 수 있음 {sum(r['_done'] for r in rows)}, 평가 뒤 {sum(not r['_done'] for r in rows)})")


def short(standard: str) -> str:
    t = CODE.sub("", standard).strip()
    return t[:18] + ("…" if len(t) > 18 else "")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--term")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init")
    p.add_argument("--items")
    p.add_argument("--force", action="store_true", help="고친 칸도 새 추천으로 덮어쓰기")
    sub.add_parser("draft")
    sub.add_parser("show")
    b = sub.add_parser("brief")
    b.add_argument("--subjects", nargs="*")
    r = sub.add_parser("roadmap")
    r.add_argument("--start", help="시작 날짜 YYYY-MM-DD(기본 오늘)")
    r.add_argument("--deadline", help="입력 마감(참고로 적기만 함, 예: 2026-12-18)")
    args = ap.parse_args()
    term = resolve_term(args.term)
    if args.cmd == "init":
        cmd_init(args, term)
    elif args.cmd == "draft":
        cmd_draft(args, term)
    elif args.cmd == "brief":
        cmd_brief(args, term)
    elif args.cmd == "roadmap":
        cmd_roadmap(args, term)
    else:
        plan = read_json(work_dir(term) / "평가계획.json")
        if not plan:
            raise SystemExit("평가계획.json 이 없습니다 — python plan.py init")
        write_plan_md(term, plan["items"])
        print(f"[완료] {work_dir(term) / '평가계획.md'}")


if __name__ == "__main__":
    main()
