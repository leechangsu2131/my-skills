"""저장소의 작업 현황을 '전장'으로 바꾼다 — 읽기만 한다.

- 성 = docs/TASKS.md 의 할 일(완료 아닌 것 + 최근 7일 안에 끝난 것), 번호 없는 S 작업은 브랜치 하나가 성 하나
- 주(州) = 그 일이 고치는 스킬. 같은 스킬의 일은 같은 주에 모인다
- 진지 = 할 일 설명의 ①②③ 단계. 작업 일지의 "①② 끝" 으로 점령 여부를 안다
- 미션 = 사람(주공)이 알아야 하거나 판단할 것: 충돌·막힘·결재(합치기)·멈춤. 쉬운 말 + 고를 것 + 명령서 + 원문
- 방면(전선) = 저장소 하나. my-skills 가 본국, 크롬 프로필 매니저 그룹이 맡은 다른 저장소(group_repos — HomePage·옵시디언 볼트…)는
  동방·남방… 그 저장소의 TASKS 표를 읽기만 해서(로컬 파일, fetch 없음) 성으로. 주 = '고칠 파일' 칸의 폴더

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


def git(*args: str, timeout: float = 60) -> str:
    # 네트워크가 멈춰도 서버 락이 풀리게 시간 제한, 인증 창이 뜨지 않게 GIT_TERMINAL_PROMPT=0
    try:
        res = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=timeout, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except subprocess.TimeoutExpired:
        return ""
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
    if s.startswith(("완료", "병합", "마무리")):   # 병합·마무리: 다른 저장소(옵시디언 볼트 등) 표의 끝난 말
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


RANGE = "~\\-～∼"
DONE_RE = re.compile(f"((?:[{CIRCLED}]\\s*(?:[{RANGE}·,]\\s*)?)+)끝(?![나내])")


def done_steps(log: str) -> list[int]:
    """'①② 끝' → [1,2], '①, ③~⑤ 끝' → [1,3,4,5]. '③ 끝나면' 은 아직 안 끝난 것이라 뺀다."""
    out: set[int] = set()
    for m in DONE_RE.finditer(log or ""):
        prev, ranging = 0, False
        for ch in m.group(1):
            if ch in CIRCLED:
                n = CIRCLED.index(ch) + 1
                out.update(range(prev + 1, n + 1) if ranging and prev else [n])
                prev, ranging = n, False
            elif ch in RANGE.replace("\\", ""):
                ranging = True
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


FRONT_NAMES = ["본국", "동방", "남방", "서방", "북방"]
# 방면마다 주 이름을 따로(본국은 PROVINCES) — 동방은 강동, 남방은 남중 땅
FRONT_PROVINCES = [PROVINCES, ["강동", "오군", "회계", "단양", "여강", "예장", "시상", "파양"],
                   ["남중", "건녕", "영창", "월수", "장가", "주제", "운남", "흥고"],
                   ["서량", "무위", "천수", "안정", "금성", "돈황", "주천", "장액"], ["요동", "현도", "낙랑", "대방", "우북평", "어양", "상곡", "대군"]]
MAX_AREAS = 8


def _remote(d: Path) -> str:
    try:
        r = subprocess.run(["git", "-C", str(d), "remote", "get-url", "origin"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=10, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        return r.stdout.strip()
    except Exception:
        return ""


def find_repo(value: str) -> Path | None:
    """매니저 group_repos 값 → 저장소 폴더. 'HomePage' 같은 이름은 my-skills 옆 폴더. 적힌 경로가 없으면
    옆 폴더들 가운데 원격 주소 끝이 같은 이름인 것(예: obsidian-vault → leechangsu 폴더). 웹 문서 주소는 None."""
    v = os.path.expandvars(str(value or "")).strip()
    if not v or v.startswith("http"):
        return None
    p = Path(v) if ("\\" in v or "/" in v) else REPO.parent / v
    if p.is_dir():
        return p
    base = Path(v).name.lower()
    for d in sorted(REPO.parent.iterdir()):
        if d.is_dir() and (d / ".git").exists():
            url = _remote(d).lower().rstrip("/")
            if url.endswith(f"/{base}.git") or url.endswith(f"/{base}"):
                return d
    return None


def tasks_file(repo: Path) -> Path | None:
    for rel in ("docs/TASKS.md", "TASKS.md", "reports/작업관리/TASKS.md"):
        if (repo / rel).is_file():
            return repo / rel
    found = sorted(repo.glob("*/TASKS.md")) + sorted(repo.glob("*/*/TASKS.md"))
    return found[0] if found else None


def area_of(files_cell: str) -> str:
    """'고칠 파일' 칸 → 주 이름. 10_NOTE/투자/… → 투자, w3d-hub/** → w3d, 3d-teacher.html → 3d, (확인만)·없음 → 확인·결정."""
    if "확인만" in files_cell or files_cell.strip().startswith(("없음", "(")) and "`" not in files_cell:
        return "확인·결정"
    found = re.findall(r"`([^`]+)`", files_cell) or [x.strip() for x in re.split(r"[,，]", files_cell)]
    f = next((x for x in found if x and not x.startswith("서버:")), "")
    if not f:
        return "기타"
    parts = [p for p in f.split("/") if p and p != "**"]
    if len(parts) >= 2:
        if re.match(r"\d\d_", parts[0]) and len(parts) >= 3:
            return parts[1][:12]
        return re.sub(r"^\d\d_", "", parts[0])[:12]
    stem = Path(parts[0]).stem if parts else f
    return (re.split(r"[-_.]", stem)[0] or "기타")[:12]


def read_front(repo: Path) -> dict[str, dict]:
    """다른 저장소의 TASKS 표(번호 | 할 일 | 고칠 파일 | 끝난 기준 | 상태 | [작업자]) — 읽기만."""
    f = tasks_file(repo)
    if not f:
        return {}
    cols: list[str] = []
    tasks, section = {}, ""
    for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("## "):
            section = clean_md(line[3:])[:40]
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0] == "번호":
            cols = cells
            continue
        if len(cells) < 3 or not re.fullmatch(r"[TS]\d{1,4}", cells[0]):
            continue
        si = cols.index("상태") if "상태" in cols else len(cells) - 1
        wi = cols.index("작업자") if "작업자" in cols else -1
        raw_status = cells[si] if si < len(cells) else ""
        title, steps = split_steps(cells[1])
        d = re.search(r"\d{4}-\d{2}-\d{2}", raw_status)
        tasks[cells[0].upper()] = {"num": cells[0].upper(), "title": title[:70] or cells[0], "steps": steps,
                                   "status": status_kind(raw_status), "status_raw": clean_md(raw_status)[:80],
                                   "done_date": d.group(0) if d else "", "area": area_of(cells[2] if len(cells) > 2 else ""),
                                   "section": section, "raw": clean_md(line)[:600],
                                   "worker": clean_md(cells[wi])[:30] if 0 <= wi < len(cells) else ""}
    return tasks


def city_for(key: str, used: set[str]) -> str:
    h = sum(ord(c) * (i + 1) for i, c in enumerate(key)) % len(CITIES)
    for k in range(len(CITIES)):
        c = CITIES[(h + k) % len(CITIES)]
        if c not in used:
            used.add(c)
            return c
    return key


def missions_for(c: dict, b: dict) -> list[dict]:
    """브랜치(부대) 하나에서 사람이 알아야 하거나 판단할 것을 쉬운 말 미션으로.
    명령서(command)에는 번호·브랜치 이름만 넣는다. 일지·제목 같은 남이 쓴 글은 넣지 않는다(붙여 넣을 지시가 섞이지 않게)."""
    city, who, br = c["city"], b.get("worker") or b.get("who") or "어느 장수", b["branch"]
    raw = f"브랜치 {br} · 작업자 {who} · 마지막 커밋 {b['when']} · main 보다 {b['ahead']}앞섬/{b['behind']}뒤처짐 · 충돌 {'없음' if b['clean'] else '있음'}\n일지: {b.get('last') or b.get('log') or b.get('subject')}"
    label = f"{city}성, {c['num']}"
    out = []
    if not b["clean"]:
        out.append({"id": f"conflict:{br}", "kind": "conflict", "icon": "🔀", "castle": c["id"],
                    "title": f"{city}성 공략로가 막혔습니다",
                    "body": f"다른 부대가 먼저 같은 길(같은 파일)을 고쳐 지나갔습니다. {who}의 부대는 본진보다 {b['behind']}걸음 뒤처져 있어, 지금 합치면 서로 부딪힙니다.",
                    "choices": [
                        {"label": "길을 다시 낸다", "recommend": True, "note": "충돌을 풀고 본진에 맞춥니다",
                         "command": f"{br} 브랜치를 main 에 맞춰 충돌을 풀어 줘 ({label})"},
                        {"label": "다른 장수에게 처음부터 다시", "note": "지금까지 한 것을 참고만 하고 새로 시작합니다",
                         "command": f"{c['num'] if c['num'] != '브랜치' else br} 일을 새 브랜치로 다시 맡길 프롬프트 만들어 줘 ({br} 는 참고만)"},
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
                         "command": f"{c['num']} 는 잠시 보류로 돌려 줘. 까닭은 {br} 일지에 있어"},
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


# ───────── 전법(스킬)·건물(공용 기반)·작업자 ─────────
BUILDINGS = [  # id, 이름, 글자, 경로, 설명
    ("armory", "병기창", "兵", "tools", "작업 도구(tools/) — 일 나누기·현황표·카탈로그"),
    ("library", "서고", "書", "docs", "문서(docs/) — 할 일 목록·작업자 안내·일지"),
    ("tower", "망루", "望", ".github", "자동 검사(.github/) — 올리면 시험이 도는 곳"),
    ("depot", "병참", "倉", "skills/_shared", "공통 부품(_shared/) — 비밀값·데이터 폴더 로더"),
    ("drill", "수련장", "練", "tests", "저장소 공용 시험(tests/)"),
]
CATEGORY_ICON = {"학교 행정": "🏛", "학생 기록·평가": "📝", "수업·교사 도구": "📚", "홈페이지": "🌐", "개인·생활": "🏠", "공통 유틸": "🔧"}


def path_key(f: str) -> str:
    parts = f.split("/")
    if parts[0] == "skills" and len(parts) > 2:
        return "skills/" + parts[1]
    return parts[0]


def history() -> dict[str, dict]:
    """원격 main 의 모든 커밋에서 경로(스킬 폴더·tools·docs …)별 커밋 수·마지막 날짜·최근 제목."""
    out: dict[str, dict] = {}
    text = git("log", "origin/main", "--format=\x01%cI\x02%s", "--name-only", timeout=120)
    for chunk in text.split("\x01")[1:]:
        head, _, files = chunk.partition("\n")
        when, _, subject = head.partition("\x02")
        for key in {path_key(f.strip()) for f in files.splitlines() if f.strip()}:
            h = out.setdefault(key, {"commits": 0, "last": when[:10], "recent": []})
            h["commits"] += 1
            if len(h["recent"]) < 3:
                h["recent"].append(subject[:80])
    return out


def count_issues(path: Path) -> dict[str, int]:
    n = {"open": 0, "backlog": 0, "resolved": 0}
    if not path.is_file():
        return n
    sec = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("## "):
            sec = "open" if "🔵" in line else "backlog" if "📌" in line else "resolved" if "🟢" in line else None
        elif line.startswith("### ") and sec:
            n[sec] += 1
    return n


def count_tests(folder: Path) -> int:
    k = 0
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in ("node_modules", ".venv", "venv", "__pycache__", ".git")]
        k += sum(1 for f in files if (f.startswith("test_") and f.endswith(".py")) or f.endswith(("_test.py", ".test.js", ".test.ts")))
    return k


def front(skill_md: Path) -> dict[str, str]:
    out = {}
    if skill_md.is_file():
        text = skill_md.read_text(encoding="utf-8", errors="replace")[:3000]
        for k in ("category", "status", "summary"):
            m = re.search(rf"^\s*{k}:\s*(.+?)\s*(?:#.*)?$", text, re.M)
            if m:
                out[k] = m.group(1).strip()
    return out


def level_of(exp: float) -> int:
    return 1 + int((exp / 3) ** 0.5)


def skills_info(hist: dict) -> list[dict]:
    """전법 = 스킬. 경험 = 해결한 이슈×3 + 시험 파일×2 + 커밋 수 → 레벨. 손상 = 진행 중 이슈(📌 백로그는 가벼운 손상)."""
    out = []
    for name in sorted(skill_names()):
        d = REPO / "skills" / name
        fm, iss, h = front(d / "SKILL.md"), count_issues(d / "ISSUES.md"), hist.get("skills/" + name, {})
        tests = count_tests(d)
        exp = iss["resolved"] * 3 + tests * 2 + h.get("commits", 0)
        cat = fm.get("category", "")
        out.append({"name": name, "category": cat, "icon": CATEGORY_ICON.get(cat, "📜"), "status": fm.get("status", ""),
                    "summary": fm.get("summary", "")[:120], "open": iss["open"], "backlog": iss["backlog"], "resolved": iss["resolved"],
                    "tests": tests, "commits": h.get("commits", 0), "last": h.get("last", ""), "exp": exp, "level": level_of(exp)})
    return sorted(out, key=lambda s: (-s["level"], s["name"]))


def buildings_info(hist: dict) -> list[dict]:
    out = []
    for bid, name, ch, path, desc in BUILDINGS:
        h = hist.get(path, {})
        c = h.get("commits", 0)
        out.append({"id": bid, "name": name, "icon": ch, "path": path, "desc": desc, "commits": c,
                    "last": h.get("last", ""), "recent": h.get("recent", []), "level": 1 + int(c ** 0.5 / 2) if c else 0})
    return out


def workers_info(work_status, claim_task, brs: list[dict]) -> list[dict]:
    """장수 자리 = 작업 일지(docs/worklog/<이름>.md)의 작업자 + 브랜치 일지의 작업자. 최근 소식 순."""
    seen: dict[str, dict] = {}

    def add(name: str, line: str, branch: str = ""):
        if not name:
            return
        m = re.match(r"(\d{4}-\d{2}-\d{2})(?:\s+(\d{2}:\d{2}))?", line or "")
        when = (m.group(1) + " " + (m.group(2) or "00:00")) if m else ""
        cur = seen.get(name)
        if cur is None or when > cur["when"]:
            seen[name] = {"id": name, "when": when, "last": (line or "")[:160], "kind": claim_task.log_kind(line or ""), "branch": branch}

    for name, line in work_status.main_worklogs():
        add(name, line)
    for b in brs:
        add(b.get("worker", ""), b.get("last", ""), b["branch"])
    return sorted(seen.values(), key=lambda w: w["when"], reverse=True)


def build(fetch: bool = False) -> dict:
    prev = os.getcwd()
    os.chdir(REPO)
    try:
        if fetch:
            git("fetch", "--all", "--prune", timeout=90)
        import claim_task
        import work_status
        skills = skill_names()
        tasks = read_tasks(skills)
        brs = work_status.branches()
        for b in brs:
            try:
                st = claim_task.branch_state("origin/" + b["branch"])
                b["worker"], b["kind"], b["last"] = st["who"], st["kind"], st["last"]
                b["loglines"] = [ln[1] if isinstance(ln, (tuple, list)) else str(ln) for ln in st.get("lines", [])]
            except Exception:
                b["worker"], b["kind"], b["last"], b["loglines"] = "", "", "", []
        try:
            workers = workers_info(work_status, claim_task, brs)
        except Exception:
            workers = []
    finally:
        os.chdir(prev)
    hist = history()

    castles: dict[str, dict] = {}
    recent = (date.today() - timedelta(days=7)).isoformat()
    for t in tasks.values():
        if t["status"] == "done" and not (t["done_date"] and t["done_date"] >= recent):
            continue
        if t["num"].startswith("S"):
            continue  # 상시 일은 브랜치마다 성 하나
        castles[t["num"]] = dict(t, id=t["num"], branches=[])
    for b in brs:  # brs 는 최근 커밋 순 — 성의 첫 부대가 가장 최근 부대
        nums = [n for n in b["tasks"] if n in castles]
        if nums:
            c = castles[nums[0]]
            c["branches"].append(b)  # 같은 번호의 부대가 여럿이어도 모두 붙인다(이어받은 부대·예전 부대)
            if c["status"] in ("open", "other"):
                c["status"] = "doing"
            continue
        s_num = next((n for n in b["tasks"] if n.startswith("S")), "")
        base = tasks.get(s_num, {})
        castles[b["branch"]] = {
            "id": b["branch"], "num": s_num or "브랜치", "title": f"{find_skill(b['branch'], skills)} {base.get('title', b['subject'])}"[:70],
            "steps": [], "status": "doing", "status_raw": "진행 중(브랜치)", "done_date": "",
            "skill": find_skill(b["branch"] + " " + b["subject"], skills), "section": base.get("section", "상시"),
            "raw": base.get("raw", ""), "branches": [b]}

    used: set[str] = set()
    for c in sorted(castles.values(), key=lambda x: x["id"]):
        c["city"] = city_for(c["id"], used)
        brl = c["branches"]
        b = brl[0] if brl else None
        if c["status"] == "doing" and any(x.get("kind") in ("PR 올림", "합칠 준비") for x in brl):
            c["status"] = "review"  # 부대가 결재를 청함 — 사라지면(합쳐지면) 함락으로 본다
        if c["status"] in ("done", "review"):
            c["done_steps"] = list(range(1, len(c["steps"]) + 1))
        else:  # 모든 부대의 일지 줄 전체에서 "①② 끝" 을 모은다
            c["done_steps"] = sorted({n for x in brl for line in (x.get("loglines") or [x.get("last", "")]) for n in done_steps(line)})
        posts = [{"name": POSTS[i % len(POSTS)][0], "icon": POSTS[i % len(POSTS)][1], "step": s,
                  "state": "taken" if (i + 1) in c["done_steps"] else "none"} for i, s in enumerate(c["steps"])]
        if b and c["status"] not in ("done", "review"):
            nxt = next((p for p in posts if p["state"] == "none"), None)
            if nxt:
                nxt["state"] = "attack"
        c["posts"] = posts
        c["missions"] = [m for x in brl for m in missions_for(c, x)]
        c["branch"] = b

    counts: dict[str, int] = {}
    for c in castles.values():
        counts[c["skill"]] = counts.get(c["skill"], 0) + 1
    order = sorted(counts, key=lambda s: (-counts[s], s))
    regions = [{"id": s, "name": PROVINCES[i] if i < len(PROVINCES) else f"변방{i}", "skill": s, "count": counts[s], "front": REPO.name}
               for i, s in enumerate(order)]
    for c in castles.values():
        c["front"] = REPO.name

    # 다른 방면: 매니저 그룹이 맡은 다른 저장소의 TASKS(읽기만)
    fronts = [{"id": REPO.name, "name": FRONT_NAMES[0], "repo": REPO.name, "group": "", "count": len(castles)}]
    try:
        import chrome_link
        group_repos = chrome_link.manager_config().get("group_repos") or {}
    except Exception:
        group_repos = {}
    pi = len(order)
    for group, value in group_repos.items():
        repo = find_repo(value)
        if not repo:
            continue
        if repo.resolve() == REPO.resolve():
            fronts[0]["group"] = group
            continue
        if any(fr["id"] == repo.name for fr in fronts):
            continue
        fid = repo.name
        ft = read_front(repo)
        fcs = {}
        for t in ft.values():
            if t["status"] == "done" and not (t["done_date"] and t["done_date"] >= recent):
                continue
            cid = f"{fid}:{t['num']}"
            fcs[cid] = dict(t, id=cid, skill=f"{fid}:{t['area']}", branches=[], branch=None, missions=[],
                            workers=[t["worker"]] if t["worker"] else [], front=fid,
                            city=city_for(cid, used), done_steps=list(range(1, len(t["steps"]) + 1)) if t["status"] == "done" else [])
            fcs[cid]["posts"] = [{"name": POSTS[i % len(POSTS)][0], "icon": POSTS[i % len(POSTS)][1], "step": s,
                                  "state": "taken" if t["status"] == "done" else "none"} for i, s in enumerate(t["steps"])]
        fcounts: dict[str, int] = {}
        for c in fcs.values():
            fcounts[c["skill"]] = fcounts.get(c["skill"], 0) + 1
        if len(fcounts) > MAX_AREAS:   # 작은 주가 너무 많으면 큰 주 7개만 두고 나머지는 '기타'로
            keep = set(sorted(fcounts, key=lambda s: (-fcounts[s], s))[:MAX_AREAS - 1])
            for c in fcs.values():
                if c["skill"] not in keep:
                    c["skill"] = f"{fid}:기타"
            fcounts = {}
            for c in fcs.values():
                fcounts[c["skill"]] = fcounts.get(c["skill"], 0) + 1
        pool = FRONT_PROVINCES[len(fronts)] if len(fronts) < len(FRONT_PROVINCES) else PROVINCES
        for i, s in enumerate(sorted(fcounts, key=lambda s: (s.endswith(":기타"), -fcounts[s], s))):
            regions.append({"id": s, "name": pool[i % len(pool)], "skill": s, "label": s.split(":", 1)[1],
                            "count": fcounts[s], "front": fid})
            pi += 1
        castles.update(fcs)
        fronts.append({"id": fid, "name": FRONT_NAMES[len(fronts)] if len(fronts) < len(FRONT_NAMES) else f"방면{len(fronts) + 1}", "repo": fid,
                       "group": group, "count": len(fcs)})
    order = [r["skill"] for r in regions]

    for c in castles.values():
        keep = ("branch", "who", "worker", "when", "age", "ahead", "behind", "clean", "files", "subject", "log", "kind", "last", "takeover")
        c["branches"] = [{k: x.get(k) for k in keep} for x in c["branches"]]
        c["branch"] = c["branches"][0] if c["branches"] else None
    missions = [m for c in castles.values() for m in c["missions"]]
    return {"generated": datetime.now().isoformat(timespec="seconds"), "live": True,
            "regions": regions, "fronts": fronts, "castles": sorted(castles.values(), key=lambda c: (order.index(c["skill"]), c["id"])),
            "missions": missions,
            "skills": skills_info(hist), "buildings": buildings_info(hist), "workers": workers,
            "summary": {"castles": len(castles), "open": sum(c["status"] == "open" for c in castles.values()),
                        "doing": sum(c["status"] == "doing" for c in castles.values()),
                        "review": sum(c["status"] == "review" for c in castles.values()),
                        "done_recent": sum(c["status"] == "done" for c in castles.values()), "missions": len(missions)}}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    data = build(fetch="--fetch" in sys.argv)
    print(json.dumps(data, ensure_ascii=False, indent=1))
