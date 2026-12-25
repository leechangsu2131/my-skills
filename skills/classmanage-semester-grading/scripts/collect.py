"""1단계 — 근거 모으기: Supabase 관찰 기록·단원평가 채점·수업 비서 진도·1학기에 넣은 글을 학생별로 묶는다.

  python collect.py [--term 2026-2]

만드는 것(<작업 폴더>/<학기>/):
  evidence.json        모든 근거(다음 단계 스크립트가 읽음)
  학생별/NN_이름.md     학생 한 명의 근거 모음(평어·행발 쓸 때 Claude 가 읽음)
  수집_요약.md          학생×과목 기록 수, 근거가 모자란 학생, 단원평가 채점 상태, 이번 학기 배운 단원
화면에는 번호와 건수만 찍는다(이름·내용은 파일에만).
Supabase 는 읽기만 한다.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from common import (SKILL, Supa, data_dir, shared_dirs, work_root, load_roster, names_in, has_other_name, parse_blocks, resolve_term, setting, shared_note,
                    term_label, term_range, work_dir, write_json)

NAME_COL = "\U0001F9D1‍\U0001F393 이름"  # class-manage 의 '🧑‍🎓 이름'
TEST_SUBJECT = {"math": "수학", "soc": "사회", "kor": "국어", "sci": "과학", "mor": "도덕", "eng": "영어",
                "mus": "음악", "art": "미술", "pe": "체육"}
LIFE_FIELDS = ("생활", "교우", "태도", "특기", "정서", "상담", "출결", "건강", "인성")


def level_cuts() -> list[float]:
    raw = setting("LEVEL_CUTS", "90,70")
    return [float(x) for x in raw.split(",") if x.strip()]


def level_names(n_cuts: int) -> list[str]:
    return ["매우잘함", "잘함", "노력요함"] if n_cuts == 2 else ["매우잘함", "잘함", "보통", "노력요함"]


def rate_level(rate: float | None) -> str | None:
    if rate is None:
        return None
    cuts = level_cuts()
    names = level_names(len(cuts))
    for cut, name in zip(cuts, names):
        if rate >= cut:
            return name
    return names[len(cuts)]


def parse_test_id(test_id: str) -> dict:
    """math-3-2-2-basic1 → {subject:수학, grade:3, semester:2, unit:2, kind:basic1}"""
    m = re.match(r"([a-z]+)-(\d)-(\d)-([0-9a-z]+)(?:-(.+))?$", test_id or "")
    if not m:
        return {"subject": "", "grade": None, "semester": None, "unit": None, "kind": test_id}
    unit = m.group(4)
    return {"subject": TEST_SUBJECT.get(m.group(1), m.group(1)), "grade": int(m.group(2)),
            "semester": int(m.group(3)), "unit": int(unit) if unit.isdigit() else unit, "kind": m.group(5) or ""}


# ─────────────────────────── 관찰 기록 ───────────────────────────
def collect_records(sb: Supa, roster: list[str], start: str, end: str, year_start: str):
    rows = sb.get("class-manage", "*")
    term, before, unmatched = defaultdict(list), defaultdict(list), 0
    for r in rows:
        day = str(r.get("날짜") or "")[:10]
        if not day or day < year_start or day > end:
            continue
        who = names_in(r.get(NAME_COL), roster)
        if not who:
            unmatched += 1
            continue
        rec = {"date": day, "subject": r.get("과목") or "", "field": r.get("분야") or "", "source": r.get("출처") or "",
               "tone": r.get("긍정도") or "", "title": r.get("기록제목") or "", "text": (r.get("내용") or "").strip(),
               "shared": len(who) > 1 or has_other_name(r.get(NAME_COL), roster)}
        for name in who:
            (term if day >= start else before)[name].append(rec)
    for d in (term, before):
        for v in d.values():
            v.sort(key=lambda x: x["date"])
    return term, before, unmatched


def collect_observations(roster: list[str], start: str, end: str):
    """수업 비서 🙋 학생 발표 메모(observations/*.csv: 날짜, 과목, 차시, 학생, 내용)."""
    out = defaultdict(list)
    files = [f for d in shared_dirs("teacherlesson-assistant") if (d / "observations").is_dir()
             for f in sorted((d / "observations").glob("*.csv"))]
    for f in files:
        for r in csv.DictReader(f.read_text(encoding="utf-8-sig").splitlines()):
            day = (r.get("날짜") or "")[:10]
            for name in names_in(r.get("학생"), roster):
                if start <= day <= end:
                    out[name].append({"date": day, "subject": r.get("과목") or "", "lesson": r.get("차시") or "",
                                      "text": (r.get("내용") or "").strip()})
    return out


# ─────────────────────────── 단원평가 ───────────────────────────
def collect_tests(sb: Supa, roster: list[str]):
    subs = sb.get("unit_test_submissions", "id,created_at,test_id,class_label,student_no,student_name")
    items = sb.get("unit_test_item_results", "submission_id,test_id,student_no,student_name,no,topic,points,score,verdict")
    topics = sb.get("unit_test_topic_results", "submission_id,test_id,student_name,topic,points,score,rate,level,level_override")
    meta_items = sb.get("unit_test_items", "test_id,no,topic,points")
    by_sub = defaultdict(list)
    for it in items:
        by_sub[it["submission_id"]].append(it)
    topic_by_sub = defaultdict(list)
    for t in topics:
        topic_by_sub[t["submission_id"]].append(t)
    test_ids = sorted({m["test_id"] for m in meta_items} | {s["test_id"] for s in subs})
    tests = {}
    for tid in test_ids:
        meta = parse_test_id(tid)
        if not meta["grade"]:
            continue  # test-ping 같은 시험용 행
        tops = Counter()
        for m in meta_items:
            if m["test_id"] == tid:
                tops[m.get("topic") or ""] += float(m.get("points") or 0)
        tests[tid] = {**meta, "topics": dict(tops), "points": sum(tops.values()), "submitted": 0, "graded": 0}

    per_student = defaultdict(dict)  # name → test_id → result
    unknown = 0
    for s in sorted(subs, key=lambda x: x["created_at"]):  # 같은 시험을 두 번 냈으면 나중 것
        tid = s["test_id"]
        if tid not in tests:
            continue
        who = names_in(s.get("student_name"), roster)  # 번호만으로는 맞추지 않음(시험용 제출·다른 반일 수 있음)
        if not who:
            unknown += 1
            continue
        name = who[0]
        rows = by_sub.get(s["id"], [])
        res = {"submitted_at": s["created_at"][:10], "graded": bool(rows), "score": None, "points": None, "rate": None,
               "topics": {}, "wrong": []}
        if rows:
            score = sum(float(r.get("score") or 0) for r in rows)
            pts = sum(float(r.get("points") or 0) for r in rows)
            res.update(score=score, points=pts, rate=round(score / pts * 100, 1) if pts else None)
            agg = defaultdict(lambda: [0.0, 0.0])
            for r in rows:
                agg[r.get("topic") or ""][0] += float(r.get("score") or 0)
                agg[r.get("topic") or ""][1] += float(r.get("points") or 0)
                if r.get("verdict") not in ("정답",):
                    res["wrong"].append({"no": r["no"], "topic": r.get("topic") or "", "verdict": r.get("verdict")})
            for topic, (sc, pt) in agg.items():
                rate = round(sc / pt * 100, 1) if pt else None
                res["topics"][topic] = {"score": sc, "points": pt, "rate": rate, "level": rate_level(rate)}
            for t in topic_by_sub.get(s["id"], []):  # 교사가 정한 평가 요소 단계가 있으면 그것이 우선
                lvl = t.get("level_override") or t.get("level")
                if lvl and t.get("topic") in res["topics"]:
                    res["topics"][t["topic"]]["level"] = lvl
                    res["topics"][t["topic"]]["from_results"] = True
                    res["topics"][t["topic"]]["teacher_set"] = bool(t.get("level_override"))
            res["level"] = rate_level(res["rate"])
        per_student[name][tid] = res
    for name, d in per_student.items():
        for tid, res in d.items():
            tests[tid]["submitted"] += 1
            tests[tid]["graded"] += res["graded"]
    return tests, per_student, unknown


# ─────────────────────────── 수업 비서 진도 ───────────────────────────
def collect_units(sb: Supa, start: str, end: str):
    lessons = {l["id"]: l for l in sb.get(
        "lesson_lessons", "id,lesson_number,title,pdf_path,subject:lesson_subjects(name),unit:lesson_units(name)")}
    slots = sb.get("lesson_slots", "lesson_id,slot_date,status", status="eq.done")
    units = defaultdict(lambda: {"first": None, "last": None, "lessons": 0, "assessments": []})
    for s in slots:
        day = (s.get("slot_date") or "")[:10]
        lesson = lessons.get(s.get("lesson_id"))
        if not lesson or not day or not (start <= day <= end):
            continue
        subj = (lesson.get("subject") or {}).get("name", "")
        unit = (lesson.get("unit") or {}).get("name", "")
        u = units[(subj, unit)]
        u["first"] = min(filter(None, [u["first"], day]))
        u["last"] = max(filter(None, [u["last"], day]))
        u["lessons"] += 1
        title = lesson.get("title") or ""
        if re.search(r"평가|수행|확인해\s*볼까|마무리", title):
            u["assessments"].append({"date": day, "lesson": lesson.get("lesson_number"), "title": title})
    out = defaultdict(list)
    for (subj, unit), u in sorted(units.items(), key=lambda kv: (kv[0][0], kv[1]["first"])):
        out[subj].append({"unit": unit, **u})
    return dict(out)


# ─────────────────────────── 지난 학기에 넣은 글 ───────────────────────────
def kind_of(path: Path, section: str, sections_path: str) -> str | None:
    name = path.name
    where = sections_path + " " + section
    if "누가" in name or "누가" in where:
        return "누가기록"
    if "진로" in where:
        return "창체_진로"
    if "자율" in where or "동아리" in where:
        return "창체_자율동아리"
    if "행동특성" in where or ("행동특성" in name and "창체" not in where):
        return "행동특성"
    for subj in ("국어", "수학", "사회", "도덕", "과학", "음악", "미술", "체육", "영어"):
        if subj == section.strip() or (subj in name and "평어" in name):
            return f"평어_{subj}"
    return None


def collect_previous(term: str, roster: list[str]) -> dict:
    """같은 해 1학기에 쓴 평어·행발·창체(2학기에 이어 쓰는 데 참고). 2학기일 때만."""
    year, sem = term.split("-")
    if sem != "2":
        return {}
    folders = shared_dirs("classmanage-evaluate-to-neis") + shared_dirs("classmanage-iscream-evaluate") + [work_root() / f"{year}-1"]
    files = []
    for folder in folders:
        if folder.is_dir():
            files += [p for p in folder.rglob(f"{year}_1학기_*.md")] + list(folder.rglob("초안/*.md"))
    files.sort(key=lambda p: p.stat().st_mtime)  # 나중 파일이 앞 파일을 덮어씀(수정본 우선)
    prev: dict = defaultdict(dict)
    used = []
    for f in files:
        try:
            blocks = parse_blocks(f.read_text(encoding="utf-8"))
        except UnicodeDecodeError:
            continue
        n = 0
        for b in blocks:
            if b.get("keep"):
                continue
            kind = kind_of(f, b["section"], b["path"])
            if not kind or (roster and b["name"] not in roster):
                continue
            prev[b["name"]][kind] = b["text"]
            n += 1
        if n:
            used.append(f"{f.name} ({n}개)")
    used += neis_previous(term, roster, prev)
    return {"files": used, "students": dict(prev)}


# 행발·창체는 학년 전체 글 한 칸이라 2학기 첫 읽기 = 1학기 최종 글. 학기말종합의견(comments)은 학기별 칸이라
# 2학기 화면을 읽어도 1학기 평어가 아니다 → 넣지 않는다.
NEIS_READ = {"behavior": ("gnrlzOpiCn", None),
             "creative": ("speclActSpablMteCn", {"20": "창체_자율동아리", "14": "창체_진로"})}


def neis_previous(term: str, roster: list[str], prev: dict) -> list[str]:
    """`neis_grading.py read <화면>` 으로 받은 나이스 글이 있으면 파일보다 우선한다.

    2026-12-03: 7/30 '수정본' 파일이 나이스 1학기 최종 글과 2명분 달랐다 — 나이스에 실제로 들어간 글이 기준.
    학기마다 **가장 먼저 읽은** 백업을 쓴다(그 뒤에는 이번 학기 글이 섞일 수 있음).
    """
    folder = work_dir(term, "나이스_백업")
    used = []
    for kind, (col, areas) in NEIS_READ.items():
        files = sorted(folder.glob(f"*_read_{kind}.json"))
        data = None
        for f in files:  # 빈 화면(조회 전)에서 읽은 것은 건너뛴다
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if any(rows for rows in d.values()):
                data, src = d, f
                break
        if not data:
            continue
        n = 0
        for key, rows in data.items():
            for r in rows:
                name = re.sub(r"\(.*?\)", "", str(r.get("stuFlnm") or "")).strip()
                text = str(r.get(col) or "").strip()
                if not name or not text or (roster and name not in roster):
                    continue
                k = areas.get(str(r.get("actScCd"))) if areas else "행동특성"
                if k:
                    prev[name][k] = text
                    n += 1
        if n:
            used.append(f"나이스 {src.name} ({n}개 — 파일보다 우선)")
    return used


# ─────────────────────────── 쓰기 ───────────────────────────
def tone_count(recs) -> str:
    c = Counter(("긍정" if "긍정" in r["tone"] else "관찰필요" if "관찰" in r["tone"] else "중립") for r in recs)
    return " · ".join(f"{k} {c[k]}" for k in ("긍정", "중립", "관찰필요") if c[k])


def dossier(term: str, stu: dict, ev: dict) -> str:
    name, no = stu["name"], stu["no"]
    L = [f"# {no}번 {name} — {term_label(term)} 근거 모음", "",
         "> 개인정보: 이 파일은 내 PC 에만 둔다. 나이스·평어에 옮길 때는 관찰된 행동만 쓰고 가정 형편·건강 같은 민감 정보는 뺀다.", ""]
    tests = ev["test_results"].get(name, {})
    L += ["## 단원평가(홈페이지 단원평가 → Supabase)", ""]
    if tests:
        L += ["| 시험 | 제출 | 점수 | 단계(자동) | 평가 요소별 |", "|---|---|---|---|---|"]
        for tid, r in sorted(tests.items()):
            if r["graded"]:
                tops = "; ".join(f"{t or '(요소 없음)'} {v['score']:g}/{v['points']:g}" + (f"→{v['level']}" if v.get("level") else "")
                                 for t, v in r["topics"].items())
                L.append(f"| {tid} | {r['submitted_at']} | {r['score']:g}/{r['points']:g} | {r.get('level') or ''} | {tops} |")
            else:
                L.append(f"| {tid} | {r['submitted_at']} | 미채점 | | |")
        L.append("")
    else:
        L += ["- 제출 기록 없음", ""]
    missing = [tid for tid in ev["tests"] if tid not in tests and ev["tests"][tid]["submitted"]]
    if missing:
        L += [f"- 안 낸 시험: {', '.join(sorted(missing))}", ""]

    recs = ev["records"].get(name, [])
    # 여러 학생 이름이 적힌 기록은 누구의 행동인지 알 수 없다(목격·피해·안내한 학생 것도 섞임, ISSUE-005) → 따로 묶는다
    shared = [r for r in recs if r["shared"]]
    by_subj = defaultdict(list)
    for r in recs:
        if not r["shared"]:
            by_subj[r["subject"] or "(과목 없음·생활)"].append(r)
    L += [f"## 이번 학기 관찰 기록 ({len(recs)}건" + (f", 그중 여러 학생 함께 {len(shared)}건" if shared else "") + ")", ""]
    for subj in sorted(by_subj, key=lambda s: (s.startswith("("), s)):
        rs = by_subj[subj]
        L += [f"### {subj} ({len(rs)}건: {tone_count(rs)})", ""]
        for r in rs:
            tag = "/".join(x for x in (r["field"], r["tone"]) if x)
            L.append(f"- {r['date']} [{tag}] {r['text']}")
        L.append("")
    if shared:
        L += [f"### 여러 학생이 함께 나오는 기록 ({len(shared)}건)", "",
              "> 이 학생의 행동이 아닐 수 있다(목격·피해·안내한 학생일 수 있음). 문장을 읽고 누구의 행동인지 가려서 쓴다.", ""]
        for r in shared:
            tag = "/".join(x for x in (r["subject"], r["field"], r["tone"]) if x)
            L.append(f"- {r['date']} [{tag}] {r['text']}")
        L.append("")
    obs = ev["observations"].get(name, [])
    if obs:
        L += [f"## 수업 비서 발표 메모 ({len(obs)}건)", ""] + [f"- {o['date']} {o['subject']} {o['lesson']}차시: {o['text']}" for o in obs] + [""]

    before = [r for r in ev["records_before"].get(name, []) if not r["subject"] or any(k in r["field"] for k in LIFE_FIELDS)]
    if before:
        L += [f"## 1학기 생활·행동 기록 ({len(before)}건 — 행동특성 연계용)", ""]
        L += [f"- {r['date']} [{r['field']}/{r['tone']}] {r['text']}" + shared_note(r) for r in before] + [""]
    prev = ev["previous"].get("students", {}).get(name, {})
    if prev:
        L += ["## 1학기에 쓴 글(나이스 입력분 — 같은 말 되풀이하지 말고 성장으로 이어 쓰기)", ""]
        L += [f"- **{k}**: {v}" for k, v in sorted(prev.items())] + [""]
    return "\n".join(L)


def late_after_grading(out: Path, ev: dict) -> dict[str, list[int]]:
    """작업 폴더 `채점/<시험>_채점초안.json` 을 만든 뒤에 새로 낸 학생 번호(2026-12-15: 수학 두 시험을 늦게 낸 학생을 우연히 봄)."""
    late = {}
    no = {s["name"]: s["no"] for s in ev["roster"]}
    for f in sorted((out / "채점").glob("*_채점초안.json")):
        tid = f.name[: -len("_채점초안.json")]
        try:
            graded = {int(k) for k in json.loads(f.read_text(encoding="utf-8")).get("scores", {})}
        except (ValueError, OSError):
            continue
        subs = {no[n] for n, r in ev["test_results"].items() if tid in r and n in no}
        if subs - graded:
            late[tid] = sorted(subs - graded)
    return late


def few_records(roster: list[dict], records: dict) -> list[tuple[int, int, int]]:
    """근거가 적은 학생 [(번호, 혼자 적힌 기록 수, 여러 학생 함께 기록 수)].
    여러 학생 이름이 함께 적힌 기록은 누구의 행동인지 알 수 없어(ISSUE-005) 이 학생의 근거 건수에 넣지 않고 따로 센다."""
    limit = int(setting("FEW_RECORDS", "5"))
    out = []
    for s in roster:
        rs = records.get(s["name"], [])
        own = sum(1 for r in rs if not r["shared"])
        if own < limit:
            out.append((s["no"], own, len(rs) - own))
    return out


def few_label(no: int, own: int, shared: int) -> str:
    return f"{no}번({own}건" + (f", 여러 학생 함께 {shared}건 별도" if shared else "") + ")"


def summary(term: str, ev: dict, roster: list[dict], unmatched: int, unknown_tests: int, late: dict | None = None) -> str:
    start, end = ev["range"]
    subjects = sorted({r["subject"] for rs in ev["records"].values() for r in rs if r["subject"]})
    L = [f"# {term_label(term)} 근거 수집 요약", "", f"- 기간: {start} ~ {end}",
         f"- 학생 {len(roster)}명, 이번 학기 관찰 기록 {sum(len(v) for v in ev['records'].values())}건(학생별로 나눈 수), "
         f"이름이 명단과 안 맞아 뺀 기록 {unmatched}건", ""]
    L += ["## 학생 × 과목 기록 수", "", "| 번호 | 이름 | " + " | ".join(subjects) + " | 생활 | 단원평가 |",
          "|---" * (len(subjects) + 4) + "|"]
    for s in roster:
        rs = ev["records"].get(s["name"], [])
        c = Counter(r["subject"] for r in rs)
        tests = ev["test_results"].get(s["name"], {})
        cells = [str(c.get(sub, "")) for sub in subjects]
        L.append(f"| {s['no']} | {s['name']} | " + " | ".join(cells) + f" | {c.get('', '')} | {len(tests)} |")
    few = [few_label(*x) for x in few_records(roster, ev["records"])]
    L += ["", f"- 기록이 적은 학생(평어 근거 부족 — 교사 기억·수행평가지로 채울 것. 여러 학생이 함께 나오는 기록은 이 학생의 근거로 세지 않음): "
              f"{', '.join(few) or '없음'}", ""]
    L += ["## 단원평가", "", "| 시험 | 과목 | 단원 | 제출 | 채점 | 평가 요소 |", "|---|---|---|---|---|---|"]
    for tid, t in sorted(ev["tests"].items()):
        L.append(f"| {tid} | {t['subject']} | {t['semester']}-{t['unit']} | {t['submitted']} | {t['graded']} | {', '.join(x for x in t['topics'] if x)} |")
    if unknown_tests:
        L.append(f"\n- 이름이 명단과 안 맞는 제출 {unknown_tests}건은 뺐다(시험용 제출 등).")
    if late:
        L.append("\n- ⚠ 채점 초안 뒤에 새로 낸 학생: " + ", ".join(f"{t} {'·'.join(map(str, v))}번" for t, v in late.items())
                 + " → `grading_answers.py fetch` 로 받아 채점·단계 보충")
    L += ["", "## 이번 학기에 배운 단원(수업 비서 진도에서 '완료' 된 차시)", ""]
    for subj, units in ev["units"].items():
        L.append(f"### {subj}")
        for u in units:
            extra = f" — 평가 관련 차시: {', '.join(str(a['lesson']) + '차시 ' + a['title'] for a in u['assessments'])}" if u["assessments"] else ""
            L.append(f"- {u['unit']} ({u['first']}~{u['last']}, {u['lessons']}차시){extra}")
        L.append("")
    if ev["previous"].get("files"):
        L += ["## 1학기 글 파일(참고로 읽음)", ""] + [f"- {f}" for f in ev["previous"]["files"]]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--term", help="학기(예: 2026-2). 없으면 오늘 날짜로 정함")
    ap.add_argument("--roster", type=Path, help="학생 명단 CSV(번호,이름). 없으면 수업 비서 명단")
    args = ap.parse_args()

    term = resolve_term(args.term)
    start, end = term_range(term)
    year_start = term_range(f"{term.split('-')[0]}-1")[0]
    roster = load_roster(args.roster)
    if not roster:
        raise SystemExit("학생 명단(번호,이름 CSV)을 찾지 못했습니다. --roster 로 알려 주세요.")
    names = [s["name"] for s in roster]
    sb = Supa()

    print(f"[수집] {term_label(term)} ({start}~{end}), 학생 {len(roster)}명")
    records, before, unmatched = collect_records(sb, names, start, end, year_start)
    print(f"  관찰 기록: 이번 학기 {sum(map(len, records.values()))}건, 1학기 {sum(map(len, before.values()))}건, 이름 안 맞음 {unmatched}건")
    tests, test_results, unknown = collect_tests(sb, names)
    print(f"  단원평가: 시험 {len(tests)}개, " + ", ".join(f"{k} 제출 {v['submitted']}·채점 {v['graded']}" for k, v in sorted(tests.items())))
    units = collect_units(sb, start, end)
    print(f"  수업 비서 진도: " + ", ".join(f"{s} {len(u)}단원" for s, u in units.items()))
    observations = collect_observations(names, start, end)
    previous = collect_previous(term, names)
    if previous.get("files"):
        print(f"  1학기 글 파일 {len(previous['files'])}개 읽음")

    ev = {"term": term, "range": [start, end], "roster": roster, "records": records, "records_before": before,
          "observations": observations, "tests": tests, "test_results": test_results, "units": units, "previous": previous}
    out = work_dir(term)
    write_json(out / "evidence.json", ev)
    folder = out / "학생별"
    folder.mkdir(exist_ok=True)
    for s in roster:
        (folder / f"{s['no']:02d}_{s['name']}.md").write_text(dossier(term, s, ev), encoding="utf-8")
    late = late_after_grading(out, ev)
    (out / "수집_요약.md").write_text(summary(term, ev, roster, unmatched, unknown, late), encoding="utf-8")
    few = [no for no, _, _ in few_records(roster, records)]
    print(f"[완료] {out}")
    print(f"  학생별 근거 {len(roster)}개, 기록이 적은 학생 번호: {few or '없음'}")
    for tid, nos in late.items():
        print(f"  ⚠ 채점 초안 뒤에 새로 냄: {tid} {nos} → python grading_answers.py fetch {tid}")


if __name__ == "__main__":
    main()
