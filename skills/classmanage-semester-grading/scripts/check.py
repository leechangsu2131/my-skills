"""5단계 — 나이스에 넣기 전 점검과 진행 현황.

  python check.py                 작업 폴더 전체 점검 + 진행 현황(점검.md)
  python check.py text <md> [--kind comments|behavior|creative]
  python check.py levels <단계배정표.md>
  python check.py final           나이스 최종 대조(neis_grading.py read … 로 받은 최신 백업) → 최종대조.md

글 점검: 나이스 바이트 수(한글 3바이트) 한도, 글 안의 학생 이름, 기재하면 안 되는 낱말(사교육·외부 수상·가정 형편·진단명 등),
명사형 종결(~함/~임/~음), 다른 학생과 거의 같은 글, 명단에서 빠진 학생, '(추정)'·'○○' 같은 남은 표시.
낱말 목록은 기재요령을 대신하지 않는다 — 걸린 것은 교사가 판단한다.
"""
from __future__ import annotations

import argparse
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from common import subject_in, load_roster, neis_size, parse_blocks, resolve_term, setting, shared_note, term_label, work_dir

DRAFTS = {"comments": "교과평어.md", "behavior": "행동특성.md", "creative": "창체.md"}
BANNED = {
    "사교육·외부": r"학원|과외|학습지\s*선생|방과\s*후\s*외부|토익|토플|TOEIC|TOEFL|HSK|JLPT|자격증|인증시험|공인",
    "교외 수상·대회": r"(교외|외부|시|도|전국)\s*(대회|경시)|수상하|입상하|최우수상|금상|은상|동상|표창|감사장|공로상",
    "기타 기재 불가": r"방과\s*후\s*학교|장학(생|금)|특허|출간|한자\s*(능력|급수)|급수\s*시험|영재교육원",
    "가정·사회경제": r"부모님?\s*(의\s*)?(직업|직장)|이혼|한부모|조손|기초\s*수급|차상위|가정\s*형편|경제적\s*어려|다문화\s*가정",
    "건강·진단": r"ADHD|우울증|자폐|틱\s*장애|약을?\s*복용|진단을?\s*받|정신과|상담\s*치료",
    "해외·특정 기관": r"해외\s*(연수|여행|체류)|어학\s*연수|유학",
    "남은 표시": r"\(추정\)|확인필요|○○|OO|학생[A-Z]|TODO|\?\?|\[\s*\]",
}
# 문장 끝 = 마침표 뒤에 빈칸·줄 끝. '2026.08.25.-2027.02.28.)' 같은 날짜 속 점은 끝이 아니다(창체 임원 재임기간, 2026-12-03).
_SENT = re.compile(r"[^\n]+?(?:[.!?](?=\s|$)|$)", re.M)
SPECIAL = re.compile(r"[×÷+±=<>○●△▲□■◇◆☆★①-⑳◦•▶▷√∞Ω¥§※→←↑↓~^#*@&|\\/\[\]{}]")
ENGLISH_OK = {"CEO", "PD", "UCC", "IT", "POP", "CF", "TV", "PAPS", "SNS", "PPT", "AI", "UN", "kg", "g", "L", "mL", "km", "m", "cm", "mm"}
PAST = re.compile(r"(였|었|았|했)(음|다)")
# 무엇을 해냈는지 드러나지 않는 서술어(교사 지적 2026-12-08: "'생각함'? '기르고 있음'은 또 뭔가? 한국어에 안 맞다")
VAGUE = {
    "생각함": "한 일을 쓰기(예: 교통사고를 문제점으로 제시함)",
    "기르고 있음": "해낸 일로 쓰기(예: 한 가지 찾아 말함)",
    "힘을 기름": "해낸 일로 쓰기(예: 한 가지 찾아 말함)",
    "연습을 하고 있음": "해낸 일로 쓰기",
    "노력하고 있음": "해낸 일로 쓰기",
    "생각해 냄": "제시함·찾아냄",
}
# 번역투·활동 나열 — 낱말을 바꾸는 게 아니라 '무엇을 해냈는지'로 다시 쓰기(교사 지적 2026-12-08:
# "번역투와 성취가 드러나지 않는 문장 모두가 문제", references/writing-guide.md '자연스러운 문장')
STIFF = {
    "를 통해": "번역투 — '~을 보고/읽고/하며'",
    "을 통해": "번역투 — '~을 보고/읽고/하며'",
    "함으로써": "번역투 — '~하여', '~하고'",
    "해당 ": "번역투 — '그'로 쓰거나 빼기",
    "에 대한": "번역투 — '~을', '~의'",
    "적인 요소": "번역투 — 구체적인 것을 쓰기",
    "제공하는": "번역투 — '주는', '있는'",
    "소요되는": "어려운 말 — '드는'",
    "면밀히": "어려운 말 — '꼼꼼히'",
    "상이하": "어려운 말 — '다르다'",
    "상이한": "어려운 말 — '다른'",
    "증대": "어려운 말 — '늘다'",
    "고찰": "어려운 말 — '살펴 정리함' 대신 해낸 일",
    "모습을 보임": "해낸 일을 바로 쓰기",
    "활동에 참여함": "활동 나열 — 그 활동에서 해낸 일을 쓰기",
    "살펴봄": "활동 나열 — 살펴서 무엇을 찾았는지 쓰기",
    "학습함": "활동 나열 — 배운 것을 어떻게 해내는지 쓰기",
    "익힘": "활동 나열 — 익혀서 무엇을 하는지 쓰기",
    "대략적으로": "노력요함도 해낸 일로(예: 한 가지 찾아 말함)",
}


def ends_nominal(sentence: str) -> bool:
    """문장 끝 한글 글자가 ㅁ·ㄻ 받침이면 명사형 종결(~함·~임·~음·~됨, ㄹ 줄기의 '이끎·풂·앎')."""
    hangul = [c for c in sentence if "가" <= c <= "힣"]
    return bool(hangul) and (ord(hangul[-1]) - 0xAC00) % 28 in (16, 10)


def dice(a: str, b: str) -> float:
    x = {a[i:i + 2] for i in range(len(a) - 1)}
    y = {b[i:i + 2] for i in range(len(b) - 1)}
    return 2 * len(x & y) / (len(x) + len(y)) if x and y else 0.0


def group_key(kind: str, b: dict) -> str:
    where = b["path"] + " " + b["section"]
    if kind == "creative":
        return "진로활동" if "진로" in where else "자율·동아리"
    if kind == "comments":
        return subject_in(b["section"], b["path"]) or "(과목 모름)"
    return "행동특성"


def check_text(path: Path, kind: str, roster: list[dict]) -> list[str]:
    names = [s["name"] for s in roster]
    blocks = parse_blocks(path.read_text(encoding="utf-8"))
    limit = int(setting(f"LIMIT_{kind.upper()}", setting("LIMIT_BYTES", "1500")))
    issues = []
    groups = defaultdict(list)
    for b in blocks:
        groups[group_key(kind, b)].append(b)
    for g, bs in groups.items():
        got = {b["name"] for b in bs}
        if names:
            miss = [f"{s['no']}번" for s in roster if s["name"] not in got]
            extra = sorted(got - set(names))
            if miss and len(got) * 2 < len(names):  # 몇 명만 고치는 파일(예: 2학기 임원 2명만 창체) — 나머지는 나이스 글 그대로
                issues.append(f"[{g}] 일부 학생만 있음({len(got)}명) — 없는 학생은 나이스 글이 바뀌지 않음")
            elif miss:
                issues.append(f"[{g}] 글이 없는 학생: {', '.join(miss)}")
            if extra:
                issues.append(f"[{g}] 명단에 없는 이름 {len(extra)}개(오타?) — 줄 {', '.join(str(b['line']) for b in bs if b['name'] in extra)}")
        bs = [b for b in bs if not b.get("keep")]
        for b in bs:
            who = f"[{g}] {b['no']}번"
            chars, nbytes = neis_size(b["text"])
            if nbytes > limit:
                issues.append(f"{who}: {chars}자·{nbytes}바이트 — 한도 {limit}바이트 넘음")
            others = [n for n in names if n in b["text"]]
            if others:
                issues.append(f"{who}: 글 안에 학생 이름이 있음({len(others)}명)")
            for label, pat in BANNED.items():
                m = re.search(pat, b["text"])
                if m:
                    issues.append(f"{who}: {label} 낱말 '{m.group(0)}'")
            sents = [s.strip() for s in _SENT.findall(b["text"]) if s.strip()]
            bad = [s for s in sents if not ends_nominal(s)]
            if bad:
                issues.append(f"{who}: 명사형으로 끝나지 않는 문장 {len(bad)}개 — '…{bad[0][-15:]}'")
            no_dot = [s for s in sents if not s.endswith(".")]
            if no_dot:
                issues.append(f"{who}: 마침표 없는 문장 {len(no_dot)}개")
            past = PAST.search(b["text"])
            if past:
                issues.append(f"{who}: 과거형 '{past.group(0)}' — 현재형 명사형(~함·~임)으로")
            for w, how in VAGUE.items():
                if w in b["text"]:
                    issues.append(f"{who}: 흐린 서술어 '{w}' — {how}")
            for w, how in STIFF.items():
                if w in b["text"]:
                    issues.append(f"{who}: '{w.strip()}' — {how}")
            sp = sorted(set(SPECIAL.findall(b["text"])))
            if sp:
                issues.append(f"{who}: 특수문자·기호 {' '.join(sp)} — 한글로 풀어 쓰기(예: ÷ → 나눗셈)")
            eng = sorted({w for w in re.findall(r"[A-Za-z]+", b["text"]) if w not in ENGLISH_OK})
            if eng:
                issues.append(f"{who}: 영어 {', '.join(eng[:5])} — 한글 원칙(일반화된 명사·도서명·단위만 예외)")
            max_s = int(setting("MAX_SENTENCES_COMMENTS", "2"))
            if kind == "comments" and len(sents) > max_s:
                issues.append(f"{who}: {len(sents)}문장 — 학교 기준 과목당 1~{max_s}문장")
        same = [f"{a['no']}·{c['no']}" for i, a in enumerate(bs) for c in bs[i + 1:]
                if dice(a["text"], c["text"]) >= float(setting("SAME_TEXT", "0.9"))]
        if same:
            issues.append(f"[{g}] 거의 같은 글 {len(same)}쌍(번호): {', '.join(same[:12])}{' …' if len(same) > 12 else ''}"
                          " — 공통 활동 문장은 괜찮지만 학생마다 다른 관찰 내용이 있는지 확인")
    waiting = [b for b in blocks if not b.get("keep") and not b.get("confirmed")]
    head = f"{len(blocks)}개 글 읽음, [확인] {len(blocks) - len(waiting)}개 · 확인 전 {len(waiting)}개"
    return [head] + issues


def check_levels(path: Path, roster: list[dict]) -> list[str]:
    from plan import parse_level_tables
    rows = parse_level_tables(path.read_text(encoding="utf-8"))
    names = {s["name"] for s in roster}
    out = [f"{len(rows)}칸 읽음"]
    by = defaultdict(lambda: defaultdict(int))
    for r in rows:
        k = "확인필요" if r["level"] == "확인필요" else "추정" if r["inferred"] else "미응시" if r["level"] == "미응시" else "확정"
        by[(r["subject"], r["code"])][k] += 1
    for (subj, code), c in by.items():
        if c["확인필요"] or c["추정"]:
            out.append(f"{subj} [{code}]: 확정 {c['확정']}, 추정 {c['추정']}, 확인필요 {c['확인필요']}, 미응시 {c['미응시']}")
    unknown = sorted({r["student"] for r in rows if names and r["student"] not in names})
    if unknown:
        out.append(f"명단에 없는 이름 {len(unknown)}개")
    odd = sorted({r["raw"] for r in rows if r["level"] not in ("매우잘함", "잘함", "보통", "노력요함", "미응시", "확인필요")})
    if odd:
        out.append(f"알 수 없는 단계 값: {odd}")
    return out


def review_sheet(path: Path, kind: str, term: str, roster: list[dict]) -> Path:
    """확인표: 학생마다 초안 글 + 그 글의 근거(단계·단원평가·관찰 기록·1학기 글) + 점검 결과를 나란히 보여 준다.
    교사는 이것을 보며 초안 파일을 고치고, 확인한 글의 머리 줄에 [확인] 을 붙인다."""
    from common import read_json
    w = work_dir(term)
    ev = read_json(w / "evidence.json", {}) or {}
    levels = read_json(w / "levels.json", []) or []
    issues = check_text(path, kind, roster)
    blocks = [b for b in parse_blocks(path.read_text(encoding="utf-8")) if not b.get("keep")]
    L = [f"# 확인표 — {path.name} ({term_label(term)})", "",
         "> 글마다 아래 근거와 맞는지, 선생님이 직접 본 모습과 맞는지 확인하고 **초안 파일**을 고친 뒤 그 학생 머리 줄을 "
         "`**번호. 이름** [확인]` 으로 바꾼다. [확인] 이 붙은 글만 나이스에 들어간다(이 확인표를 고쳐도 반영되지 않음).",
         "> 확인할 것: ① 근거에 없는 활동·성과가 들어가지 않았나 ② 단계(매우잘함/잘함/노력요함)와 문장의 수준이 맞나 "
         "③ 다른 학생과 바뀌거나 같은 글이 아닌가 ④ 기재 금지 내용·표현은 없나", ""]
    for b in blocks:
        g = group_key(kind, b)
        name = b["name"]
        L += [f"## [{g}] {b['no']}. {name} — {'✅ 확인함' if b.get('confirmed') else '☐ 확인 전'} (초안 {b['line']}째 줄)", "",
              f"> {b['text']}", ""]
        mine = [x for x in issues if x.startswith(f"[{g}] {b['no']}번")]
        if mine:
            L += ["- ⚠ " + x.split(":", 1)[1].strip() for x in mine]
        if kind == "comments":
            for r in levels:
                if r["subject"] == g and r["student"] == name:
                    L.append(f"- 단계 [{r['code']}] {r['level']}{'(추정)' if r['kind'] == '추정' else ''} — {r['basis']}")
            recs = [r for r in ev.get("records", {}).get(name, []) if r["subject"] == g]
        else:
            recs = [r for r in ev.get("records", {}).get(name, []) if not r["subject"] or kind == "behavior"]
        L += [f"- 관찰 {r['date']} [{r['field']}/{r['tone']}] {r['text']}{shared_note(r)}" for r in recs[-8:]]
        if len(recs) > 8:
            L.append(f"- (관찰 기록 {len(recs) - 8}건 더 — 학생별/{b['no']:02d}_{name}.md)")
        prev = (ev.get("previous", {}).get("students", {}).get(name, {}))
        key = {"comments": f"평어_{g}", "behavior": "행동특성"}.get(kind, "창체_진로" if g == "진로활동" else "창체_자율동아리")
        if prev.get(key):
            L.append(f"- 1학기 글: {prev[key]}")
        L.append("")
    out = path.with_name(f"확인표_{path.stem}.md")
    out.write_text("\n".join(L), encoding="utf-8")
    return out


def progress(term: str) -> list[str]:
    w = work_dir(term)
    steps = [("근거 모으기(collect.py)", w / "evidence.json"), ("나이스 평가 항목 읽기(neis_grading.py items)", w / "나이스_평가항목.json"),
             ("평가 계획(plan.py init)", w / "평가계획.json"), ("성취수준 초안(plan.py draft)", w / "단계배정표.md")]
    steps += [(f"초안 {v}", w / "초안" / v) for v in DRAFTS.values()]
    out = []
    for label, p in steps:
        out.append(f"- [{'x' if p.exists() else ' '}] {label}" + (f" — {datetime.fromtimestamp(p.stat().st_mtime):%m-%d %H:%M}" if p.exists() else ""))
    backups = sorted((w / "나이스_백업").glob("*.json")) if (w / "나이스_백업").is_dir() else []
    saved = sorted({re.sub(r"^\d+_\d+_", "", b.stem) for b in backups if not b.stem.split("_", 2)[-1].startswith("read")})
    out.append(f"- 나이스에 저장한 기록(백업 기준): {', '.join(saved) or '아직 없음'}")
    return out


def _latest_read(w: Path, kind: str, ext: str) -> Path | None:
    ps = sorted((w / "나이스_백업").glob(f"*_read_{kind}.{ext}"))
    return ps[-1] if ps else None


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def final_check(term: str, roster: list[dict]) -> Path:
    """나이스 최종 대조(12-22 교차 점검을 담임끼리 하게 되어 만듦): `neis_grading.py read …` 로 받은 최신 백업을
    ① 빈칸 ② 점검 규칙(초안에 쓰는 것과 같은 규칙 — 전담 과목 글도) ③ [확인]된 초안과 다른 칸 ④ 성취수준 단계배정과 다른 칸으로 본다.
    나이스에 들어간 그대로를 보므로 다른 선생님이 학생부를 펼쳐 보는 점검을 대신한다. 결과는 번호만(작업 폴더 최종대조.md)."""
    import json
    w = work_dir(term)
    names = {s["name"]: s["no"] for s in roster}
    L = [f"# {term_label(term)} 나이스 최종 대조 ({datetime.now():%Y-%m-%d %H:%M})", "",
         "> `neis_grading.py read comments|levels|behavior|creative` 로 받은 최신 백업 기준. 다시 받은 뒤 `python check.py final`.", ""]
    for kind in DRAFTS:
        src = _latest_read(w, kind, "md")
        L += [f"## {DRAFTS[kind].split('.')[0]} — 나이스 {src.name[:13] if src else '(읽은 백업 없음)'}", ""]
        if not src:
            L += [f"- `python neis_grading.py read {kind}` 먼저", ""]
            continue
        blocks = parse_blocks(src.read_text(encoding="utf-8"), keep_lines=(kind == "creative"))
        neis = defaultdict(dict)
        for b in blocks:
            neis[group_key(kind, b)][b["name"]] = b["text"]
        heads = re.findall(r"^##\s+(.+)$", src.read_text(encoding="utf-8"), re.M)
        groups = list(neis) + [g for g in (group_key(kind, {"path": h, "section": h}) for h in heads) if g not in neis]
        L.append("**빈칸**")
        for g in groups:
            miss = [f"{s['no']}" for s in roster if not neis[g].get(s["name"])]
            L.append(f"- [{g}] {len(roster) - len(miss)}/{len(roster)}" + (f" — 빈칸 {len(miss)}명: {', '.join(miss)}번" if miss else " ✅"))
        issues = [x for x in check_text(src, kind, roster)[1:] if "글이 없는 학생" not in x and "일부 학생만" not in x]
        L += ["", f"**점검 규칙** ({len(issues)}건)"] + ([f"- {x}" for x in issues] or ["- 걸린 것 없음 ✅"])
        drafts = [w / "초안" / DRAFTS[kind]] + (sorted(p for p in (w / "초안").glob("*평어.md") if p.name != DRAFTS[kind])
                                                if kind == "comments" else [])
        same, diff, empty = 0, [], []
        for p in drafts:
            if not p.exists():
                continue
            for b in parse_blocks(p.read_text(encoding="utf-8"), keep_lines=(kind == "creative")):
                if b.get("keep") or not b.get("confirmed"):
                    continue
                g = group_key(kind, b) if kind != "comments" else (subject_in(b["section"], b["path"], p.name) or "(과목 모름)")
                now = neis.get(g, {}).get(b["name"])
                if not now:
                    empty.append(f"{g} {b['no']}번")
                elif _norm(now) == _norm(b["text"]):
                    same += 1
                else:
                    diff.append(f"{g} {b['no']}번")
        L += ["", f"**[확인]된 초안과 대조**: 같음 {same}" + (f", 다름 {len(diff)}: {', '.join(diff)}" if diff else "")
              + (f", 나이스 빈칸 {len(empty)}: {', '.join(empty)}" if empty else ""),
              "  (다름 = 초안 저장 뒤 나이스에서 누가 고쳤거나 초안을 나중에 고친 것 — 어느 쪽이 맞는지 확인)", ""]
    src = _latest_read(w, "levels", "json")
    L += [f"## 성취수준 — 나이스 {src.name[:13] if src else '(읽은 백업 없음)'}", ""]
    if src:
        rows = json.loads(src.read_text(encoding="utf-8"))
        plan = {(r["subject"], r["code"], r["student"]): r["level"] for r in json.loads((w / "levels.json").read_text(encoding="utf-8"))} \
            if (w / "levels.json").exists() else {}
        by = defaultdict(lambda: {"n": 0, "blank": [], "diff": []})
        for r in rows:
            d = by[r["subject"]]
            d["n"] += 1
            no = names.get(r["student"], "?")
            want = plan.get((r["subject"], r["code"], r["student"]))
            if not r["level"]:
                if want != "미응시":
                    d["blank"].append(f"{no}({r['code']})")
            elif want and want != "미응시" and want != r["level"]:
                d["diff"].append(f"{no}({r['code']} 배정 {want}·나이스 {r['level']})")
        for subj, d in by.items():
            planned = any(k[0] == subj for k in plan)
            L.append(f"- {subj}: {d['n']}칸" + ("" if planned else " (단계배정표에 없는 과목 — 전담)")
                     + (f", 빈칸 {len(d['blank'])}: {', '.join(d['blank'][:10])}{' …' if len(d['blank']) > 10 else ''}" if d["blank"] else "")
                     + (f", 배정과 다름 {len(d['diff'])}: {', '.join(d['diff'])}" if d["diff"] else "")
                     + (" ✅" if not d["blank"] and not d["diff"] else ""))
        L.append("- (미응시로 배정한 칸의 빈칸은 정상이라 세지 않음)")
    else:
        L.append("- `python neis_grading.py read levels` 먼저")
    out = w / "최종대조.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--term")
    sub = ap.add_subparsers(dest="cmd")
    t = sub.add_parser("text")
    t.add_argument("file", type=Path)
    t.add_argument("--kind", choices=list(DRAFTS), default=None)
    lv = sub.add_parser("levels")
    lv.add_argument("file", type=Path)
    rv = sub.add_parser("review", help="확인표 만들기(초안 글 + 근거 + 점검)")
    rv.add_argument("file", type=Path)
    rv.add_argument("--kind", choices=list(DRAFTS), default=None)
    sub.add_parser("final", help="나이스 최종 대조: read 로 받은 최신 백업의 빈칸·점검 규칙·초안과 다른 칸·성취수준 → 최종대조.md")
    args = ap.parse_args()
    term = resolve_term(args.term)
    roster = load_roster()
    if args.cmd == "final":
        p = final_check(term, roster)
        print(p.read_text(encoding="utf-8"))
        return
    if args.cmd == "text":
        kind = args.kind or next((k for k, v in DRAFTS.items() if v.split(".")[0] in args.file.name), "comments")
        print("\n".join(check_text(args.file, kind, roster)))
        return
    if args.cmd == "levels":
        print("\n".join(check_levels(args.file, roster)))
        return
    if args.cmd == "review":
        kind = args.kind or next((k for k, v in DRAFTS.items() if v.split(".")[0] in args.file.name), "comments")
        print(f"[확인표] {review_sheet(args.file, kind, term, roster)}")
        return
    w = work_dir(term)
    L = [f"# {term_label(term)} 성적처리 점검", "", "## 진행 현황", ""] + progress(term) + [""]
    if (w / "단계배정표.md").exists():
        L += ["## 단계배정표", ""] + [f"- {x}" for x in check_levels(w / "단계배정표.md", roster)] + [""]
    for kind, fname in DRAFTS.items():
        p = w / "초안" / fname
        if p.exists():
            L += [f"## {fname}", ""] + [f"- {x}" for x in check_text(p, kind, roster)] + [""]
    (w / "점검.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
