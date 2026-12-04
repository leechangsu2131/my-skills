"""저장소의 작업 현황을 '전장'으로 바꾼다 — 읽기만 한다.

- 성 = docs/TASKS.md 의 할 일(완료 아닌 것 + 최근 7일 안에 끝난 것), 번호 없는 S 작업은 브랜치 하나가 성 하나
- 주(州) = 그 일이 고치는 스킬. 같은 스킬의 일은 같은 주에 모인다
- 진지 = 할 일 설명의 ①②③ 단계. 작업 일지의 "①② 끝" 으로 점령 여부를 안다
- 미션 = 사람(주공)이 알아야 하거나 판단할 것: 충돌·막힘·결재(합치기)·멈춤. 쉬운 말 + 고를 것 + 명령서 + 원문

    python scripts/camp_state.py           # JSON 출력(시험용)
    python scripts/camp_state.py --fetch   # 먼저 git fetch
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]          # my-skills
sys.path.insert(0, str(REPO / "tools"))

CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
# 진지 이름: 단계 순서대로 (삼국지 공성의 흔한 구성)
POSTS = [("목책", "🪵"), ("성문", "🚪"), ("망루", "🗼"), ("성벽", "🧱"), ("해자", "🌊"), ("내성", "🏯"), ("병량고", "🌾"), ("본성", "👑")]
PROVINCES = ["사례", "예주", "기주", "연주", "서주", "청주", "형주", "양주", "익주", "옹주", "량주", "병주", "유주", "교주", "한중", "남만"]
CITIES = ["낙양", "허창", "업", "장안", "성도", "건업", "양양", "강릉", "장사", "무릉", "영릉", "계양", "한중", "완", "하비", "소패",
          "북해", "평원", "남피", "진류", "복양", "여남", "수춘", "여강", "오군", "회계", "시상", "강하", "신야", "상용", "자동", "강주",
          "영안", "건녕", "운남", "천수", "무위", "안정", "서량", "진양", "상당", "북평", "양평", "하내", "홍농", "광릉", "낭야", "제남",
          "단양", "영천", "남양", "파군", "무도", "음평", "가맹관", "호로관", "사수관", "동관", "검각", "정군산", "맥성", "번성", "합비",
          "유수", "적벽", "관도", "백제성", "면죽", "부릉", "오장원", "기산", "가정", "위흥", "신성", "여양", "역경", "거록", "계교"]


def git(*args: str) -> str:
    res = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return res.stdout.strip()


def clean_md(s: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
    return re.sub(r"\*\*|`", "", s).strip()


def skill_names() -> list[str]:
    root = REPO / "skills"
    return sorted((p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))), key=len, reverse=True)


def find_skill(text: str, skills: list[str]) -> str:
    for s in skills:  # 긴 이름부터 — teacherlesson-assistant 가 teacherlesson 보다 먼저
        if s in text:
            return s
    return "공용"


SECTION_SKILL = {"수업 비서": "teacherlesson-assistant"}  # 스킬 이름이 안 적힌 줄은 절 제목으로


def skill_of_row(cells: list[str], section: str, skills: list[str]) -> str:
    s = find_skill(cells[2] + " " + cells[1], skills)
    if s == "공용":
        s = next((v for k, v in SECTION_SKILL.items() if k in section or k in cells[1]), s)
    return s


def status_kind(raw: str) -> str:
    s = re.sub(r"^[RPT]\s*·\s*", "", raw.strip())
    if s.startswith("완료"):
        return "done"
    if "검토" in s:
        return "review"
    if s.startswith("진행"):
        return "doing"
    if s.startswith("열림"):
        return "open"
    return "other"


def split_steps(desc: str) -> tuple[str, list[str]]:
    parts = re.split(f"[{CIRCLED}]", desc)
    title = clean_md(parts[0]).rstrip(":：—- ")
    steps = [clean_md(p).strip(" ·,.;") for p in parts[1:]]
    return title, [s[:90] for s in steps if s]


def done_steps(log: str) -> list[int]:
    """'①② 끝', '①~③ 끝' → [1,2,3]"""
    out: set[int] = set()
    for m in re.finditer(f"([{CIRCLED}~·,\\s]+)끝", log or ""):
        seq = m.group(1)
        nums = [CIRCLED.index(c) + 1 for c in seq if c in CIRCLED]
        if "~" in seq and len(nums) >= 2:
            out.update(range(nums[0], nums[-1] + 1))
        out.update(nums)
    return sorted(out)


def read_tasks(skills: list[str]) -> dict[str, dict]:
    text = git("show", "origin/main:docs/TASKS.md")
    if not text:
        p = REPO / "docs" / "TASKS.md"
        text = p.read_text(encoding="utf-8") if p.is_file() else ""
    tasks, section = {}, ""
    for line in text.splitlines():
        if line.startswith("## "):
            section = clean_md(line[3:])[:40]
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or not re.fullmatch(r"[TS]\d{1,3}", cells[0]):
            continue
        num = cells[0].upper()
        title, steps = split_steps(cells[1])
        raw_status = cells[-1]
        d = re.search(r"\d{4}-\d{2}-\d{2}", raw_status)
        tasks[num] = {"num": num, "title": title[:70] or num, "steps": steps, "status": status_kind(raw_status),
                      "status_raw": clean_md(raw_status)[:80], "done_date": d.group(0) if d else "",
                      "skill": skill_of_row(cells, section, skills), "section": section,
                      "raw": clean_md(line)[:600]}
    return tasks


def city_for(key: str, used: set[str]) -> str:
    h = sum(ord(c) * (i + 1) for i, c in enumerate(key)) % len(CITIES)
    for k in range(len(CITIES)):
        c = CITIES[(h + k) % len(CITIES)]
        if c not in used:
            used.add(c)
            return c
    return key


def missions_for(c: dict) -> list[dict]:
    """사람이 알아야 하거나 판단할 것을 쉬운 말 미션으로."""
    b = c.get("branch")
    if not b:
        return []
    city, who, br = c["city"], b.get("worker") or b.get("who") or "어느 장수", b["branch"]
    raw = f"브랜치 {br} · 작업자 {who} · 마지막 커밋 {b['when']} · main 보다 {b['ahead']}앞섬/{b['behind']}뒤처짐 · 충돌 {'없음' if b['clean'] else '있음'}\n일지: {b.get('log') or b.get('subject')}"
    label = f"{city}성 ({c['num']} {c['title'][:30]})"
    out = []
    if not b["clean"]:
        out.append({"id": f"conflict:{br}", "kind": "conflict", "icon": "🔀", "castle": c["id"],
                    "title": f"{city}성 공략로가 막혔습니다",
                    "body": f"다른 부대가 먼저 같은 길(같은 파일)을 고쳐 지나갔습니다. {who}의 부대는 본진보다 {b['behind']}걸음 뒤처져 있어, 지금 합치면 서로 부딪힙니다.",
                    "choices": [
                        {"label": "길을 다시 낸다", "recommend": True, "note": "충돌을 풀고 본진에 맞춥니다",
                         "command": f"{br} 브랜치를 main 에 맞춰 충돌을 풀어 줘 ({label})"},
                        {"label": "다른 장수에게 처음부터 다시", "note": "지금까지 한 것을 참고만 하고 새로 시작합니다",
                         "command": f"{c['num']} 를 새 브랜치로 다시 맡길 프롬프트 만들어 줘 ({br} 는 참고만)"},
                    ], "raw": raw})
    kind = b.get("kind", "")
    if kind == "막힘":
        reason = (b.get("last") or "").split("막힘", 1)[-1].strip(" —-:")
        out.append({"id": f"blocked:{br}", "kind": "blocked", "icon": "🧱", "castle": c["id"],
                    "title": f"{city}성 수비 장수의 계략에 막혔습니다",
                    "body": f"{who}이(가) 더 나아가지 못하고 주공의 판단을 기다립니다." + (f" 까닭: {reason[:120]}" if reason else ""),
                    "choices": [
                        {"label": "책사에게 해법을 묻는다", "recommend": True, "note": "막힌 까닭을 읽고 풀 방법을 정리합니다",
                         "command": f"{br} 가 막혔대. 일지 까닭 읽고 풀 방법 정리해 줘 ({label})"},
                        {"label": "이 성은 잠시 두고 철수", "note": "TASKS 에 보류로 적습니다",
                         "command": f"{c['num']} 는 잠시 보류로 돌려 줘. 까닭: {reason[:60]}"},
                    ], "raw": raw})
    if kind in ("PR 올림", "합칠 준비") or c["status"] == "review":
        out.append({"id": f"review:{br}", "kind": "review", "icon": "🏳", "castle": c["id"],
                    "title": f"{city}성 성주가 항복을 청합니다",
                    "body": f"{who}의 부대가 {city}성을 거의 함락했습니다. 주공이 살펴보고 받아들이면(합치면) 성이 우리 것이 됩니다." + ("" if b["clean"] else " 다만 길이 겹쳐 있어 먼저 풀어야 합니다."),
                    "choices": [
                        {"label": "살펴보고 받아들인다", "recommend": True, "note": "검토한 뒤 문제가 없으면 본진(main)에 합칩니다",
                         "command": f"{br} 검토하고 문제 없으면 main 에 합쳐 줘 ({label})"},
                        {"label": "고칠 점을 일러 돌려보낸다", "note": "검토 의견을 남기고 작업자가 고치게 합니다",
                         "command": f"{br} 검토해서 고칠 점만 정리해 줘 ({label})"},
                    ], "raw": raw})
    if b.get("takeover") and kind not in ("막힘", "PR 올림"):
        out.append({"id": f"stalled:{br}", "kind": "stalled", "icon": "💤", "castle": c["id"],
                    "title": f"{city}성 부대가 멈췄습니다",
                    "body": f"{who}의 부대가 소식이 없습니다({b['takeover']}). 다른 장수가 이어받을 수 있습니다.",
                    "choices": [
                        {"label": "다른 장수에게 이어받게 한다", "recommend": True, "note": "빈 작업자에게 이어받기 프롬프트를 줍니다",
                         "command": f"빈 작업자에게 줄 {c['num']} 이어받기 프롬프트 만들어 줘 ({br})"},
                    ], "raw": raw})
    return out


def build(fetch: bool = False) -> dict:
    prev = os.getcwd()
    os.chdir(REPO)
    try:
        if fetch:
            git("fetch", "--all", "--prune")
        import claim_task
        import work_status
        skills = skill_names()
        tasks = read_tasks(skills)
        brs = work_status.branches()
        for b in brs:
            try:
                st = claim_task.branch_state("origin/" + b["branch"])
                b["worker"], b["kind"], b["last"] = st["who"], st["kind"], st["last"]
            except Exception:
                b["worker"], b["kind"], b["last"] = "", "", ""
    finally:
        os.chdir(prev)

    castles: dict[str, dict] = {}
    recent = (date.today() - timedelta(days=7)).isoformat()
    for t in tasks.values():
        if t["status"] == "done" and not (t["done_date"] and t["done_date"] >= recent):
            continue
        if t["num"].startswith("S"):
            continue  # 상시 일은 브랜치마다 성 하나
        castles[t["num"]] = dict(t, id=t["num"], branch=None)
    for b in brs:
        nums = [n for n in b["tasks"] if n in castles]
        if nums:
            c = castles[nums[0]]
            if c["branch"] is None:
                c["branch"] = b
                if c["status"] in ("open", "other"):
                    c["status"] = "doing"
            continue
        s_num = next((n for n in b["tasks"] if n.startswith("S")), "")
        base = tasks.get(s_num, {})
        castles[b["branch"]] = {
            "id": b["branch"], "num": s_num or "브랜치", "title": f"{find_skill(b['branch'], skills)} {base.get('title', b['subject'])}"[:70],
            "steps": [], "status": "doing", "status_raw": "진행 중(브랜치)", "done_date": "",
            "skill": find_skill(b["branch"] + " " + b["subject"], skills), "section": base.get("section", "상시"),
            "raw": base.get("raw", ""), "branch": b}

    used: set[str] = set()
    for c in sorted(castles.values(), key=lambda x: x["id"]):
        c["city"] = city_for(c["id"], used)
        b = c["branch"]
        if b and (b.get("kind") in ("PR 올림", "합칠 준비") or c["status"] == "review"):
            c["done_steps"] = list(range(1, len(c["steps"]) + 1))
        else:
            c["done_steps"] = done_steps(b.get("last", "") if b else "")
        posts = [{"name": POSTS[i % len(POSTS)][0], "icon": POSTS[i % len(POSTS)][1], "step": s,
                  "state": "taken" if (i + 1) in c["done_steps"] else "none"} for i, s in enumerate(c["steps"])]
        if b and c["status"] != "done":
            nxt = next((p for p in posts if p["state"] == "none"), None)
            if nxt:
                nxt["state"] = "attack"
        c["posts"] = posts
        c["missions"] = missions_for(c)

    counts: dict[str, int] = {}
    for c in castles.values():
        counts[c["skill"]] = counts.get(c["skill"], 0) + 1
    order = sorted(counts, key=lambda s: (-counts[s], s))
    regions = [{"id": s, "name": PROVINCES[i] if i < len(PROVINCES) else f"변방{i}", "skill": s, "count": counts[s]} for i, s in enumerate(order)]

    for c in castles.values():
        if c["branch"]:
            c["branch"] = {k: c["branch"].get(k) for k in ("branch", "who", "worker", "when", "age", "ahead", "behind", "clean", "files", "subject", "log", "kind", "last", "takeover")}
    missions = [m for c in castles.values() for m in c["missions"]]
    return {"generated": datetime.now().isoformat(timespec="seconds"), "live": True,
            "regions": regions, "castles": sorted(castles.values(), key=lambda c: (order.index(c["skill"]), c["id"])),
            "missions": missions,
            "summary": {"castles": len(castles), "open": sum(c["status"] == "open" for c in castles.values()),
                        "doing": sum(c["status"] == "doing" for c in castles.values()),
                        "review": sum(c["status"] == "review" for c in castles.values()),
                        "done_recent": sum(c["status"] == "done" for c in castles.values()), "missions": len(missions)}}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    data = build(fetch="--fetch" in sys.argv)
    print(json.dumps(data, ensure_ascii=False, indent=1))
