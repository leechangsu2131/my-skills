"""하루 기록(제미나이 정리본 md) → 갈래별로 나눠 일정DB 시트·Notion·옵시디언 볼트에 넣는다.

    python intake.py plan  [파일]                       # 어디에 무엇을 넣을지 표만 (아무것도 안 바꿈)
    python intake.py apply [파일] [--skip sheet,notion]   # 표대로 넣기 — 교사가 표를 보고 동의한 뒤에만
    python intake.py route [파일]                       # 볼트 몫은 옵시디언 작업자에게, 나머지는 바로(녹음 하루 기록은 자동)

- 파일을 안 주면 데이터 폴더(내 문서\\my-skills-data\\personal-daily-intake\\inbox)의 가장 최근 .md.
- 여러 번 돌려도 같은 것을 두 번 넣지 않는다: 일정DB는 키, Notion 독서는 책 제목, 볼트 노트는 파일 이름,
  daily 노트는 입력 지문(<!-- intake:... -->)으로 확인한다. 실패가 없으면 입력 파일을 inbox\\done 으로 옮긴다.
- 기존 노트는 고치지 않는다(볼트 규칙). 과목 노트에 덧붙일 요령, 학생 기록, 투자 일지 등은 '후보'로만 보여 준다.
- 민감 조각(학생 이름·가족·건강 등)은 화면에 제목을 내지 않는다. 볼트에는 그대로 넣되 `민감: true`를 단다
  (볼트는 비공개 — 공개 전에 그 표시로 찾아 뺀다. 운용지침 v15 보완 2026-11-27).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent
SKILLS = SKILL_DIR.parent
sys.path.insert(0, str(SKILLS / "_shared"))
sys.path.insert(0, str(SKILLS / "school-todo-kakao"))
from skill_env import data_dir, env_values, load_env  # noqa: E402
from schooltodo.sync import make_key  # noqa: E402  일정DB 키를 sync 와 똑같이 만든다

SKILL = "personal-daily-intake"
DOMAINS = ("수업", "학급", "투자", "자기", "관계", "DIY", "생산성", "횡단")
SOURCE = "하루기록"  # 일정DB '출처' 칸 — 직접 쓴 행·자동 행과 구분
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass
class Piece:
    kind: str
    title: str
    fields: dict = field(default_factory=dict)

    @property
    def sensitive(self) -> bool:
        return self.fields.get("민감", "").strip().startswith("예") or self.kind == "학생"

    def get(self, key: str) -> str:
        return self.fields.get(key, "").strip()


@dataclass
class Doc:
    date: str
    pieces: list
    body: str  # 앞머리를 뺀 본문(제미나이 정리본 그대로)
    digest: str


@dataclass
class Action:
    dest: str  # sheet | notion-reading | vault-note | candidate | daily
    where: str
    piece: Piece
    data: dict = field(default_factory=dict)


# ---------- 읽기 ----------

def _strip_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        lines = t.splitlines()
        lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        t = "\n".join(lines)
    return t.strip() + "\n"


def parse(text: str, fallback_date: str = "") -> Doc:
    text = _strip_fence(text.replace("\r\n", "\n"))
    fm, body = {}, text
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            for line in text[4:end].splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    fm[k.strip()] = v.strip()
            body = text[end + 4:].lstrip("\n")
    day = fm.get("date") or fallback_date
    if not DATE_RE.fullmatch(day or ""):
        raise SystemExit("날짜를 알 수 없어요 — 앞머리에 date: YYYY-MM-DD 를 넣거나 파일 이름을 날짜로 하세요.")
    sections = {}
    for chunk in re.split(r"^## ", body, flags=re.M)[1:]:
        name, _, rest = chunk.partition("\n")
        sections[name.strip()] = rest
    pieces = []
    for chunk in re.split(r"^### ", sections.get("조각", ""), flags=re.M)[1:]:
        head, _, rest = chunk.partition("\n")
        m = re.match(r"\s*\[([^\]]+)\]\s*(.*)", head)
        if not m:
            continue
        p, last = Piece(m.group(1).strip(), m.group(2).strip()), None
        for line in rest.splitlines():
            f = re.match(r"^\s*[-*]\s*([^:：]{1,12})[:：]\s*(.*)$", line)
            if f and f.group(1).strip() not in p.fields:
                last = f.group(1).strip()
                p.fields[last] = f.group(2).strip()
            elif last and line.strip():
                p.fields[last] += " " + line.strip()
        pieces.append(p)
    return Doc(day, pieces, body, hashlib.sha256(text.encode("utf-8")).hexdigest()[:12])


# ---------- 나누기 ----------

def safe_name(title: str) -> str:
    name = re.sub(r'[\\/:*?"<>|#^\[\]]+', " ", title)
    return re.sub(r"\s+", " ", name).strip(" .")[:80] or "제목 없음"


# [개선] 조각의 대상 → 이슈를 적을 곳(스킬 폴더 또는 저장소). 위에서부터 먼저 맞는 것.
TARGETS = (
    (r"수업\s*비서|교시|수업\s*흐름|수업\s*준비|녹음|받아쓰기", "teacherlesson-assistant"),
    (r"지도서|차시\s*나누", "teacherlesson-guide"),
    (r"진도|시간표", "teacherlesson-schedule"),
    (r"하루\s*기록|제미나이\s*스킬|정리기", "personal-daily-intake"),
    (r"일정\s*DB|일정\s*시트|카톡\s*알림|아침\s*알림|할\s*일\s*알림", "school-todo-kakao"),
    (r"투자\s*시트|매매|포트폴리오", "invest-sheet(GitLab)"),
    (r"옵시디언|볼트|PKM|노트\s*정리", "personal-obsidansystem-main"),
    (r"홈페이지|웹\s*사이트|HomePage", "HomePage"),
    (r"나이스|NEIS", "admin-neis-bot"),
    (r"에듀파인|품의|기안|공문", "admin-edufine"),
    (r"하이톡|하이클래스|알림장", "admin-hitalk-sender"),
    (r"노트북\s*LM|NotebookLM", "util-notebooklm"),
    (r"크롬\s*프로필|크롬\s*창", "util-chrome-profiles"),
    (r"학생\s*기록|누가\s*기록|평가", "classmanage-student-classifier"),
)


def guess_target(text: str) -> str:
    for pat, target in TARGETS:
        if re.search(pat, text or "", re.I):
            return target
    return "(대상 확인 필요)"


def add_idea(path: Path, doc: Doc, p: Piece, target: str) -> bool:
    """개선 아이디어를 데이터 폴더 ideas.json 에 적는다(같은 날·같은 제목이면 건너뜀). 새로 적었으면 True."""
    ideas = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    if any(x["date"] == doc.date and x["title"] == p.title for x in ideas):
        return False
    ideas.append({"no": max((x["no"] for x in ideas), default=0) + 1, "date": doc.date, "title": p.title,
                  "content": p.get("내용"), "target": target, "sensitive": p.sensitive, "status": "new"})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ideas, ensure_ascii=False, indent=1), encoding="utf-8")
    return True


def real_date(day: str) -> date | None:
    """'2026-11-31' 처럼 모양만 날짜면 None."""
    try:
        return date.fromisoformat(day)
    except ValueError:
        return None


def plan(doc: Doc) -> list:
    acts = []
    for p in doc.pieces:
        k, nat = p.kind, p.get("성격")
        if k in ("할일", "일정"):
            m = DATE_RE.search(p.get("날짜·기한") or p.get("날짜") or p.get("기한"))
            cat = "개인" if k == "할일" else ("출장" if "출장" in p.get("종류") else "학교")
            day = m.group(0) if m else doc.date
            warn = "" if real_date(day) else " ⚠ 없는 날짜"  # apply 전에 표에서 보이게
            acts.append(Action("sheet", f"일정DB · {cat} · {day}{warn}", p, {"date": day, "cat": cat, "text": p.title}))
        elif k == "수업" and "후기" in nat:
            acts.append(Action("vault-note", f"10_NOTE/수업/{safe_name(p.title)}.md", p,
                               {"domain": "수업", "engine": "experiment", "type": "후기", "topic": p.get("과목·차시")}))
        elif k == "수업" and "아이디어" in nat:
            acts.append(Action("vault-note", f"00_Inbox/{safe_name(p.title)}.md", p,
                               {"domain": "수업", "engine": "", "type": "idea", "topic": p.get("과목·차시")}))
        elif k == "수업" and "요령" in nat:
            acts.append(Action("candidate", "과목 노트 '진행 방식'에 덧붙일 후보 (기존 노트 — 교사 확인 뒤)", p))
        elif k == "생각":
            dom = p.get("domain")
            acts.append(Action("vault-note", f"00_Inbox/{safe_name(p.title)}.md", p,
                               {"domain": dom if dom in DOMAINS else "", "engine": "", "type": "단상", "topic": ""}))
        elif k == "독서":
            acts.append(Action("notion-reading", "Notion 독서 DB", p, {"book": p.get("책") or p.title}))
        elif k == "학생":
            acts.append(Action("candidate", "학생 기록 DB 후보 — classmanage-student-classifier 로", p))
        elif k == "투자":
            acts.append(Action("candidate", "투자시트 분위기 일지 후보 — personal-invest-sheet 로", p))
        elif k in NOTION_KINDS:
            acts.append(Action("notion-" + NOTION_KINDS[k][0], f"Notion {NOTION_KINDS[k][1]}", p))
        elif k == "개선":
            tgt = guess_target(" ".join((p.get("대상"), p.title, p.get("내용"))))
            acts.append(Action("idea", f"개선 아이디어 → {tgt} ISSUES 후보", p, {"target": tgt}))
        else:
            acts.append(Action("daily", "daily 에만", p))
    return acts


def shown(p: Piece, i: int) -> str:
    return f"(민감 조각 {i} — 제목 숨김)" if p.sensitive else p.title


def notion_closed(dest: str, day: date) -> bool:
    """업무·습관 Notion 은 NOTION_UNTIL 까지만 — 그 뒤에는 daily 에만(독서 DB 는 계속)."""
    return dest in ("notion-work", "notion-habit") and day > NOTION_UNTIL


def table(doc: Doc, acts: list, today: date | None = None) -> str:
    today = today or date.today()
    out = [f"{doc.date} 하루 기록 — 조각 {len(doc.pieces)}개 (민감 {sum(p.sensitive for p in doc.pieces)}개)",
           f"모든 조각 → 볼트 daily/{doc.date}.md", "", "| # | 갈래 | 조각 | 보낼 곳 |", "|---|---|---|---|"]
    for i, a in enumerate(acts, 1):
        where = f"daily 에만 (Notion 은 {NOTION_UNTIL} 까지)" if notion_closed(a.dest, today) else a.where
        out.append(f"| {i} | {a.piece.kind} | {shown(a.piece, i)} | {where} |")
    return "\n".join(out)


# ---------- 쓰기 ----------

def note_text(doc: Doc, a: Action) -> str:
    d, p = a.data, a.piece
    fm = ["---", f"domain: {d['domain']}", f"engine: {d['engine']}",
          f"topic: [{d['topic']}]" if d["topic"] else "topic:", f"type: {d['type']}"]
    if p.sensitive:
        fm.append("민감: true")
    fm.append("---")
    body = [f"# {p.title}", ""]
    if p.get("내용"):
        body += [p.get("내용"), ""]
    res = p.get("공명")
    if res and not res.startswith("없음"):
        body += ["## 공명", res, ""]
    body += [f"원문: [[daily/{doc.date}]]", ""]
    return "\n".join(fm + body)


def feelings(doc: Doc) -> list:
    """[일기] 조각의 감정 이모지(겹치지 않게, 나온 순서대로)."""
    said = "".join(p.get("감정") for p in doc.pieces if p.kind == "일기")
    return list(dict.fromkeys(c for c in said if c in EMOTIONS))


def add_feelings(text: str, feel: list) -> str:
    """이미 있는 daily 앞머리의 `감정:` 에 새 감정을 더한다(없으면 줄을 만듦).
    한 줄 `[..]` 도, 옵시디언 속성 편집기의 여러 줄 `- ..` 목록도 읽고, 있던 값은 남긴다."""
    end = text.find("\n---", 4)
    if not feel or not text.startswith("---\n") or end == -1:
        return text
    head, rest = text[:end], text[end:]
    m = re.search(r"^감정:.*(?:\n(?:[ \t]+.*|-(?: .*)?))*", head, re.M)  # 아래 딸린 목록 줄까지
    old = re.sub(r"^[ \t]*-[ \t]+", "", m.group(0)[len("감정:"):], flags=re.M) if m else ""
    have = [v for v in (x.strip(" \t\"'") for x in re.split(r"[\n,\[\]]", old)) if v and v != "-"]
    line = f"감정: [{', '.join(dict.fromkeys(have + feel))}]"
    return (head[:m.start()] + line + head[m.end():] if m else head + "\n" + line) + rest


def write_daily(vault: Path, doc: Doc, sent: list, now: datetime) -> str:
    path = vault / "daily" / f"{doc.date}.md"
    marker = f"<!-- intake:{doc.digest} -->"
    sens = any(p.sensitive for p in doc.pieces)
    tail = "\n## 보낸 곳\n" + ("\n".join(sent) if sent else "- 없음 (daily 에만)") + f"\n{marker}\n"
    if path.exists():
        old = path.read_text(encoding="utf-8")
        if marker in old:
            # 지난번에 실패해 이번에 들어간 것만 그 기록의 '보낸 곳'에 더한다
            head = old[:old.index(marker)]
            listed = {ln.split(" → ")[0] for ln in head[head.rfind("## 보낸 곳"):].splitlines()}
            missing = [ln for ln in sent if ln.split(" → ")[0] not in listed]
            if not missing:
                return f"daily/{doc.date}.md — 이미 넣은 기록, 건너뜀"
            at = head.rfind("## 보낸 곳")  # 이 기록의 절만 — 앞 기록의 '없음' 줄은 둔다(ISSUE-019)
            head = head[:at] + head[at:].replace("## 보낸 곳\n- 없음 (daily 에만)\n", "## 보낸 곳\n")
            path.write_text(head + "\n".join(missing) + "\n" + old[old.index(marker):], encoding="utf-8")
            return f"daily/{doc.date}.md — 보낸 곳 {len(missing)}줄 더함"
        if sens and "\n민감: true" not in old.split("\n---", 1)[0] and old.startswith("---\n"):
            head, end, rest = old.partition("\n---")
            head, n = re.subn(r"^민감:.*$", "민감: true", head, count=1, flags=re.M)  # `민감: false` 가 있으면 바꿈
            old = (head if n else head.replace("---\n", "---\n민감: true\n", 1)) + end + rest
        old = add_feelings(old, feelings(doc))
        body = re.sub(r"^# .*\n", "", doc.body, count=1)
        path.write_text(old.rstrip("\n") + f"\n\n---\n# 추가 기록 ({now:%H:%M})\n\n" + body.rstrip("\n") + "\n" + tail,
                        encoding="utf-8")
        return f"daily/{doc.date}.md — 덧붙임"
    path.parent.mkdir(parents=True, exist_ok=True)
    fm = ["---", "type: 일지", f"date: {doc.date}", "source: gemini"] + (["민감: true"] if sens else []) + ["---", ""]
    fm[-2:-2] = [f"감정: [{', '.join(feelings(doc))}]"] if feelings(doc) else []
    path.write_text("\n".join(fm) + doc.body.rstrip("\n") + "\n" + tail, encoding="utf-8")
    return f"daily/{doc.date}.md — 새로 만듦"


# 갈래 → (Notion 쓰기 종류, 표에 보일 이름). DB id 는 중앙 .env PERSONAL_DAILY_INTAKE__NOTION_<종류>_DB_ID
NOTION_KINDS = {"업무": ("work", "업무일지"), "습관": ("habit", "습관기록")}
# daily 앞머리 `감정:` 에 쓰는 이모지 (gem_prompt.md 와 같은 목록)
EMOTIONS = "😀🤩😢😭😤🤔🤯😴🤒"
# Notion 은 이 날까지만 쓴다 — 그 뒤 업무·습관은 볼트 daily 에만(교사 결정 2026-12-22 "올해까지는 노션 업무일지에 넣자").
# 독서 DB 는 계속 쓴다(같은 날 "노션 독서db는 계속 쓸것 같다")
NOTION_UNTIL = date(2026, 12, 31)
HABIT_WORDS = ("운동", "독서", "명상", "물", "일찍", "감사")  # 습관기록 체크 칸 이름에 든 낱말


def _title(text: str) -> dict:
    return {"title": [{"text": {"content": text[:1900]}}]}


class Notion:
    def __init__(self, token: str, reading_db: str, ids: dict | None = None):
        self.token, self.reading_db, self.ids = token, reading_db, ids or {}
        self._schemas, self._projects = {}, None

    def _call(self, path: str, body: dict | None = None, method: str | None = None) -> dict:
        req = urllib.request.Request(
            "https://api.notion.com/v1/" + path, data=json.dumps(body).encode("utf-8") if body is not None else None,
            headers={"Authorization": "Bearer " + self.token, "Notion-Version": "2022-06-28",
                     "Content-Type": "application/json"}, method=method)
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)

    # --- 공용 ---
    def db(self, kind: str) -> str:
        if not self.ids.get(kind):
            raise RuntimeError(f"중앙 .env 에 PERSONAL_DAILY_INTAKE__NOTION_{kind.upper()}_DB_ID 가 없어요(python intake.py notion)")
        return self.ids[kind]

    def schema(self, db: str) -> dict:
        if db not in self._schemas:
            self._schemas[db] = self._call(f"databases/{db}", method="GET")["properties"]
        return self._schemas[db]

    def query(self, db: str, flt: dict) -> list:
        return self._call(f"databases/{db}/query", {"filter": flt, "page_size": 5}).get("results", [])

    def create(self, db: str, props: dict, lines: list[str]) -> None:
        children = [{"object": "block", "type": "paragraph",
                     "paragraph": {"rich_text": [{"type": "text", "text": {"content": ln[:1900]}}]}} for ln in lines if ln]
        self._call("pages", {"parent": {"database_id": db}, "properties": props, "children": children})

    def projects(self) -> list[tuple[str, str]]:
        """(프로젝트 이름, page id) — 업무 조각을 프로젝트에 이을 때. 프로젝트 DB 가 없으면 빈 목록."""
        if self._projects is None:
            self._projects = []
            db, cursor = self.ids.get("project"), None
            while db:
                body = {"page_size": 100, **({"start_cursor": cursor} if cursor else {})}
                d = self._call(f"databases/{db}/query", body)
                for pg in d.get("results", []):
                    props = pg.get("properties", {})
                    name = "".join(x.get("plain_text", "") for x in props.get("업무", {}).get("title", []))
                    sel = (props.get("프로젝트", {}).get("select") or {}).get("name", "")
                    for n in {name.strip(), sel.strip()}:
                        if len(n) >= 2:
                            self._projects.append((n, pg["id"]))
                if not d.get("has_more"):
                    break
                cursor = d.get("next_cursor")
        return self._projects

    # --- 갈래별 ---
    def add_work(self, p: "Piece", day: str) -> str:
        db = self.db("work")
        if self.query(db, {"and": [{"property": "이름", "title": {"equals": p.title}},
                                   {"property": "날짜", "date": {"equals": day}}]}):
            return "이미 있음"
        props = {"이름": _title(p.title), "날짜": {"date": {"start": day}}}
        text = " ".join((p.title, p.get("내용"), p.get("관련")))
        hits = sorted((n for n in self.projects() if n[0].lower() in text.lower()), key=lambda n: -len(n[0]))
        if hits and "프로젝트 DB" in self.schema(db):
            props["프로젝트 DB"] = {"relation": [{"id": hits[0][1]}]}
        self.create(db, props, [p.get("내용"), f"원문: Obsidian daily/{day}.md"])
        return "새 행" + (f" (프로젝트 '{hits[0][0]}')" if hits else "")

    def add_habit(self, p: "Piece", day: str) -> str:
        db = self.db("habit")
        boxes = [k for k, v in self.schema(db).items() if v.get("type") == "checkbox"]
        said = p.get("습관") or f"{p.title} {p.get('내용')}"
        tick = [b for b in boxes if any(w in b and w in said for w in HABIT_WORDS)]
        if not tick:
            return "체크할 습관 칸을 못 찾음 — daily 에만"
        props = {b: {"checkbox": True} for b in tick}
        rows = self.query(db, {"property": "Date", "date": {"equals": day}})
        if rows:
            self._call(f"pages/{rows[0]['id']}", {"properties": props}, method="PATCH")
            return "그날 줄에 체크: " + ", ".join(tick)
        self.create(db, {"Name": _title(day), "Date": {"date": {"start": day}}, **props}, [])
        return "새 줄에 체크: " + ", ".join(tick)

    def add_book(self, book: str, review: str, day: str) -> str:
        found = self._call(f"databases/{self.reading_db}/query",
                           {"filter": {"property": "책제목", "title": {"equals": book}}, "page_size": 1})
        if found.get("results"):
            return "이미 있음 — 건너뜀(기존 행은 손으로)"
        props = {"책제목": {"title": [{"text": {"content": book}}]},
                 "읽은기간": {"date": {"start": day}}}
        if review:
            props["한줄평"] = {"rich_text": [{"text": {"content": review[:1900]}}]}
        self._call("pages", {"parent": {"database_id": self.reading_db}, "properties": props})
        return "새 행"


# `notion` 명령이 보이는지 확인하는 DB — (갈래, 제목에 들어갈 낱말). 업무·습관은 NOTION_UNTIL 까지만 본다
NOTION_WANTED = (("독서", "독서"), ("업무", "업무일지"), ("습관", "습관"))
NOTION_HOWTO = """Notion 에서 연결하는 법(DB 마다 한 번):
  1. Notion 에서 그 DB(또는 DB 가 든 페이지 — 예: '독서 DB')를 연다
  2. 오른쪽 위 ··· → '연결'(Connections) → '{bot}' 를 찾아 누르고 '확인'
     (페이지에 연결하면 그 안의 DB 들이 함께 열린다)
  3. 다시 python intake.py notion 으로 ✅ 가 되는지 본다"""


def notion_status(call) -> tuple[str, list[tuple[str, str, str | None]]]:
    """(연결 이름, [(갈래, 찾는 낱말, 찾은 DB 제목 또는 None)]). call(경로, 본문 또는 None) → JSON."""
    me = call("users/me", None)
    found, cursor = [], None
    while True:
        body = {"filter": {"property": "object", "value": "database"}, "page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        d = call("search", body)
        found += ["".join(x.get("plain_text", "") for x in db.get("title", [])) for db in d.get("results", [])]
        if not d.get("has_more"):
            break
        cursor = d.get("next_cursor")
    rows = [(kind, word, next((t for t in found if word in t), None)) for kind, word in NOTION_WANTED]
    return me.get("name") or "(이름 모름)", rows


def show_notion(call=None, today: date | None = None) -> int:
    """연결이 되는지와 DB 가 보이는지. call 을 주면(시험) 그것으로 묻는다."""
    if call is None:
        token = os.environ.get("NOTION_TOKEN", "").strip()
        if not token:
            print("중앙 .env 에 NOTION_TOKEN 이 없어요.")
            return 1

        def call(path, body):
            req = urllib.request.Request(
                "https://api.notion.com/v1/" + path, data=json.dumps(body).encode("utf-8") if body is not None else None,
                headers={"Authorization": "Bearer " + token, "Notion-Version": "2022-06-28",
                         "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)

    bot, rows = notion_status(call)
    closed = (today or date.today()) > NOTION_UNTIL
    if closed:
        rows = [r for r in rows if r[0] == "독서"]
    print(f"Notion 연결 이름: {bot}")
    for kind, word, title in rows:
        print(f"{'✅' if title else '❌'} {kind}: " + (f"'{title}' 보임" if title else f"'{word}' 가 든 DB 가 안 보임 — 공유 필요"))
    if closed:
        print(f"업무일지·습관기록은 {NOTION_UNTIL} 까지만 썼어요 — 지금은 볼트 daily 에만.")
    if any(t is None for _, _, t in rows):
        print("\n" + NOTION_HOWTO.format(bot=bot))
    return 0


def open_sheet():
    from schooltodo.db import SheetsDb
    return SheetsDb.from_env()


def open_notion() -> Notion:
    token = os.environ.get("NOTION_TOKEN", "").strip()
    db = os.environ.get("NOTION_READING_DB_ID", "").strip()  # .env 의 PERSONAL_DAILY_INTAKE__ 접두어는 load_env 가 뗀다
    if not token or not db:
        raise RuntimeError("중앙 .env 에 NOTION_TOKEN 과 PERSONAL_DAILY_INTAKE__NOTION_READING_DB_ID 가 필요해요")
    ids = {k: os.environ.get(f"NOTION_{k.upper()}_DB_ID", "").strip() for k in ("work", "habit", "project")}
    return Notion(token, db, ids)


def apply(doc: Doc, acts: list, vault: Path, sheet=None, notion=None, skip=(), now=None, ideas: Path | None = None,
          before=(), failed: list | None = None):
    """(보낸 곳 줄들, 화면 줄들, 실패 수). sheet·notion 은 필요할 때 여는 함수나 객체. ideas: 개선 아이디어 목록 파일.
    before: daily '보낸 곳'에 먼저 넣을 줄(이미 보낸 것). failed: 주면 못 넣은 Action 을 여기에 담는다."""
    now = now or datetime.now()
    ideas = ideas or data_dir(SKILL) / "ideas.json"
    sent, screen, fails = list(before), [], 0

    def note(i, a, result, ok=True, record=True):
        nonlocal fails
        fails += 0 if ok else 1
        if not ok and failed is not None:
            failed.append(a)
        screen.append(f"{'✅' if ok else '❌'} {i}. {shown(a.piece, i)} → {a.where}: {result}")
        if ok and record and a.dest != "daily":
            label = f"[{a.piece.kind}] {a.piece.title}"
            sent.append(f"- {label} → " + (f"[[{a.where[:-3]}]]" if a.dest == "vault-note" else a.where)
                        + ("" if a.dest in ("candidate", "idea") else f" ({result})"))

    # 일정DB: 한 번에 읽고 한 번에 넣는다
    sheet_acts = [(i, a) for i, a in enumerate(acts, 1) if a.dest == "sheet"]
    if sheet_acts and "sheet" in skip:
        for i, a in sheet_acts:
            note(i, a, "건너뜀(--skip)", ok=False)
    elif sheet_acts:
        waiting = []  # 아직 결과를 말하지 않은 것 — 시트에 실제로 들어간 뒤에만 '새 행'
        for i, a in sheet_acts:
            if real_date(a.data["date"]):
                waiting.append((i, a))
            else:  # 날짜 하나가 틀려도 나머지는 넣는다
                note(i, a, "실패: 없는 날짜 — md 의 날짜를 고치고 다시 apply", ok=False)
        try:
            db = sheet() if callable(sheet) else sheet
            have = {r.get("키", "") for r in db.rows()}
            rows, new = [], []
            for i, a in waiting:
                d = a.data
                key = make_key(real_date(d["date"]), d["text"])
                if key in have:
                    new.append((i, a, "이미 있음"))
                    continue
                have.add(key)
                rows.append({"키": key, "날짜": d["date"], "구분": d["cat"], "내용": d["text"], "상태": "", "출처": SOURCE})
                new.append((i, a, "새 행"))
            db.append(rows)
            for i, a, result in new:
                note(i, a, result)
        except Exception as e:  # noqa: BLE001 — 시트가 안 돼도 나머지는 넣는다
            for i, a in waiting:
                note(i, a, f"실패: {e}", ok=False)

    nt = None
    for i, a in enumerate(acts, 1):
        if a.dest == "sheet":
            continue
        try:
            if a.dest == "vault-note" and "vault" in skip:
                note(i, a, "옵시디언 작업자에게 맡김", record=False)  # 보낸 곳에는 실제로 쓴 쪽이 적는다
            elif a.dest == "vault-note":
                path = vault / a.where
                if path.exists():
                    note(i, a, "같은 이름 노트가 있어 건너뜀")
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(note_text(doc, a), encoding="utf-8")
                note(i, a, "새 노트")
            elif a.dest.startswith("notion-"):
                if notion_closed(a.dest, now.date()):  # 안 보냈으니 '보낸 곳'에도 안 적는다
                    note(i, a, f"Notion 은 {NOTION_UNTIL:%Y}년까지만 — daily 에만", record=False)
                    continue
                if "notion" in skip:
                    note(i, a, "건너뜀(--skip)", ok=False)
                    continue
                nt = nt or (notion() if callable(notion) else notion)
                if a.dest == "notion-reading":
                    note(i, a, nt.add_book(a.data["book"], a.piece.get("내용"), doc.date))
                else:
                    note(i, a, getattr(nt, "add_" + a.dest[len("notion-"):])(a.piece, doc.date))
            elif a.dest == "idea":
                new = add_idea(ideas, doc, a.piece, a.data["target"])
                note(i, a, "아이디어 목록에 적음 (python intake.py ideas)" if new else "이미 적혀 있음")
            else:
                note(i, a, "후보" if a.dest == "candidate" else "daily 에만")
        except Exception as e:  # noqa: BLE001
            note(i, a, f"실패: {e}", ok=False)

    if "vault" not in skip:
        screen.insert(0, "✅ " + write_daily(vault, doc, sent, now))
    return sent, screen, fails


# ---------- 나눠 맡기기(route) — 볼트 몫은 옵시디언 작업자, 나머지는 여기서 ----------
# 교사 결정 2026-12-22: "옵시디언 관리하는 크롬에게 맡겨서 넣는게 맞지 싶다"(ISSUE-009)

FOREMAN = SKILLS / "util-worker-foreman" / "foreman.py"
VAULT_GROUP = "옵시디언"

HANDOFF = """옵시디언 볼트(GitLab home-group5760246/obsidian-vault)에 하루 기록 하나를 넣어 주세요. 먼저 볼트 CLAUDE.md → PKM_Rules/작업자_가이드.md 를 읽고 그 규칙대로 합니다.

붙인 파일 `{name}` 은 선생님이 {date} 의 일을 {how} 조각 {n}개로 나눈 정리본입니다(앞머리 date, '## 조각' 아래 ### [갈래] 제목, '## 원문'). 받아쓰기라 어색한 문장이 있을 수 있습니다 — 뜻이 의심되면 고치지 말고 '선생님 확인'에 적어 주세요.

할 일 (새 파일만 — 그날 일지에 덧붙이는 것 말고는 기존 노트를 고치지 않음):
1. `daily/{date}.md` 를 새로 만들어 정리본을 그대로 넣는다(앞머리 type: 일지, date: {date}, source: {source}{sens}{feel}). 이미 그 파일이 있으면 앞 내용은 그대로 두고 맨 끝에 `## 추가 기록` 절로 이어 붙인다(그날 말한 것은 일지 하나에 싹 다 — 선생님 2026-12-24, 덧붙이기만 승인). 이때 앞머리에 감정·민감 속성이 빠져 있으면 더한다(감정은 있던 것에 합침).
2. 새 노트 — 본문 끝에 `원문: [[daily/{date}]]`:
{notes}
3. 나머지 조각은 기존 노트에 흡수할 후보만 '어느 노트에 무엇을' 한 줄씩 — 고치지 말고 다음 승인 묶음 후보로 일지에 남긴다.
4. 민감 조각(학생·가족 등)은 노트로 따로 빼지 않고 daily 에만.
5. 일정·할 일(시트), 개선 아이디어, 학생 기록(Supabase)은 총괄이 볼트 밖에서 이미 처리 — 하지 않는다. 업무·습관 조각은 일지에만 남긴다(Notion 은 2026-12-31 로 끝).
6. 새 노트를 만들기 전에 조각 요지를 '## 원문'과 견준다 — 원문과 다르면 원문대로 고쳐 쓰고 일지에 적는다(정리는 AI 가 한 것). 원문은 한 글자도 고치지 않는다.
{lesson}
새 파일만이면 가이드 규칙 4 대로 main 에 바로 올려도 되고, 일지에 덧붙였으면 규칙 5 대로 합니다. 결과는 `reports/작업관리/worklog/claude-web-{worker}.md` 와 TASKS 새 번호로 남기고, 끝에 `[상태] 하는 일 / 끝낸 것 / 다음 / 막힘` 한 줄을 붙여 주세요."""


LESSON = """7. 수업 반성 — 함께 붙인 전사본 {files} 을 읽고 수업마다 새 노트 하나 `10_NOTE/수업/<주어 + 핵심 주장 제목>.md` (domain 수업, engine experiment, type 후기, topic 알맞게, 끝에 `출처: [[{date}]]`).
   - 절: 한 일(과목·쪽·흐름 두세 줄) / 잘된 것 / 아쉬운 것 / 다음에 해 볼 것(1~2개, 바로 할 수 있게). 짧게 — 한 화면 안.
   - '잘된 것·아쉬운 것'은 전사의 시각 `[분:초]` 을 근거로 달고, 근거가 없으면 쓰지 않는다. 네 판단에는 `AI 생각:` 을 붙인다. `## 공명` 은 선생님이 직접 한 말만(없으면 비움).
   - 전사는 소리만이다 — 조용한 구간은 아이들이 쓰거나 짝과 말하는 중일 수 있으니 '활동 없음'으로 보지 않는다. 받아쓰기가 틀린 낱말은 지어내 고치지 말고 넘긴다.
   - 볼트의 앞선 수업 노트에서 같은 점(되풀이되는 어려움·잘 통한 방법)이 있으면 `연결:` 로 잇고 한 줄로 적는다.
   - 학생 이름은 쓰지 않는다(한 학생). 전사본은 볼트에 넣지 않는다. `00_Inbox` 에 같은 수업의 자동 요약 노트가 있으면 고치지 말고 합칠 후보로만 적는다.
{facts}"""


def lesson_text(day: str, lessons=(), note: str = "") -> str:
    if not lessons:
        return ""
    return LESSON.format(date=day, files=", ".join(f"`{Path(x).name}`" for x in lessons),
                         facts=f"   - 선생님이 알려 준 사실: {note}\n" if note else "")


def handoff_text(doc: Doc, acts: list, name: str, worker: str, source: str = "녹음", lessons=(), note: str = "") -> str:
    notes = [f"   - `{a.where}` ← [{a.piece.kind}] {a.piece.title} (domain: {a.data['domain'] or '알맞게'}, "
             f"engine: {a.data['engine'] or '없음'}, type: {a.data['type']})"
             for a in acts if a.dest == "vault-note" and not a.piece.sensitive]
    how = ("혼자 말한 녹음을 받아쓰고 '하루 기록 정리기' 지침으로" if source == "녹음"
           else "제미나이에 말해 '하루 기록 정리기' 지침으로")
    return HANDOFF.format(name=name, date=doc.date, how=how, n=len(doc.pieces), source=source, worker=worker,
                          lesson=lesson_text(doc.date, lessons, note),
                          sens=", 민감: true" if any(p.sensitive for p in doc.pieces) else "",
                          feel=f", 감정: [{', '.join(feelings(doc))}]" if feelings(doc) else "",
                          notes="\n".join(notes) or "   - 새 노트로 뺄 조각 없음(daily 만)")


def handoff_vault(md: Path, doc: Doc, acts: list, source: str = "녹음", run=None, lessons=(), note: str = "") -> str:
    """볼트 몫(하루 기록)을 옵시디언 그룹 작업자에게 맡긴다."""
    folder = data_dir(SKILL) / "handoff"
    folder.mkdir(parents=True, exist_ok=True)
    sent_md = folder / f"{md.stem}.md"   # 매니저가 나중에 붙일 수 있어 옮기지 않을 자리에 — inbox 것은 route 가 done 으로 옮긴다
    shutil.copy2(md, sent_md)
    return send_vault_job(folder / f"{md.stem}.txt", lambda worker: handoff_text(doc, acts, md.name, worker, source, lessons, note),
                          f"옵시디언 볼트에 {doc.date} 하루 기록 추가" + ("·수업 반성" if lessons else ""),
                          "총괄이 맡김 — 하루 기록 자동 나눠 넣기(볼트 몫은 옵시디언 작업자)", "새 하루 기록 — 앞 대화와 다른 일",
                          [sent_md, *lessons], ("하루 기록", "daily", "볼트"), run)


def send_vault_job(txt: Path, make_text, subject: str, why: str, new_why: str, files=(), words=("볼트",), run=None) -> str:
    """옵시디언 그룹 작업자에게 새 대화로 맡긴다(util-worker-foreman pick → drafts → send). personal-knowledge-inbox 도 씀.
    맡긴 작업자 이름을 돌려주고, 못 맡기면 RuntimeError(현황판이 없는 PC·빈 작업자 없음 등)."""
    import subprocess
    run = run or subprocess.run

    def call(*args) -> str:
        r = run([sys.executable, str(FOREMAN), *args], capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=420, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return (r.stdout or "") + (r.stderr or "")

    out = call("pick", *words, "--group", VAULT_GROUP)
    m = re.search(r"추천:\s*(\S+)\s*→", out)
    if not m:
        raise RuntimeError("맡길 옵시디언 작업자 없음 — " + (out.strip().splitlines() or ["pick 답 없음"])[-1][:120])
    ready = out.split("맡길 수 있음", 1)[-1].split("\n###", 1)[0]   # 하루 기록 전문 작업자가 비어 있으면 그 작업자(전문 → 추천 순)
    expert = re.search(rf"^- (\d+) .*전문: [^·\n]*{re.escape(words[0])}", ready, re.M)
    worker = expert.group(1) if expert else m.group(1)
    txt.parent.mkdir(parents=True, exist_ok=True)
    txt.write_text(make_text(worker), encoding="utf-8")
    out = call("drafts", worker, "--new", "--subject", subject, "--why", why, "--new-why", new_why, "--text-file", str(txt),
               *[x for f in files for x in ("--file", str(Path(f).resolve()))], "--approve")
    if "✋" in out:
        raise RuntimeError(f"{worker} 초안 막힘 — " + out[out.index("✋"):][:150])
    out = call("send", worker)
    if "⏳" in out:   # 매니저가 글을 들고 선생님이 손 떼길 기다림 — 실패로 보고 볼트에도 쓰면 노트가 두 벌(12-24, ISSUE-010)
        return f"{worker}(손을 떼면 보냄 — 30분 안에 못 보내면 매니저 '적어 둔 일'에 남음)"
    if "✉" not in out:
        raise RuntimeError(f"{worker} 에게 못 보냄 — " + (out.strip().splitlines() or ["send 답 없음"])[-1][:150])
    return worker


# ---------- 학급에 남길 일 → '초등3학년 대상 학생 관리' 프로젝트(그 창이 Supabase class-manage 에 기록) ----------
# 교사 결정 2026-12-24: "학급의 기록할 일이면 슈파베이스에 … 엣지c에서 3학년 대상학생관리 프로젝트에 말하면 잘해줄거야"(ISSUE-011)

CLASS_PROJECT = "초등3학년 대상 학생 관리"

CLASS_HANDOFF = """{date} 학급에서 있었던 일입니다. 선생님이 말로 한 것을 받아썼습니다. 이 프로젝트에서 늘 하던 대로 학생별로 나눠 Supabase 학생 기록(class-manage)에 남겨 주세요.

- 말에 없는 내용은 더하지 않습니다. 날짜는 {date}, 출처는 선생님이 직접 한 말입니다.
- 받아쓰기라 이름이 틀릴 수 있습니다. 명단과 맞춰 보고, 누구인지 확실하지 않으면 넣지 말고 물어봐 주세요.
- 같은 날 같은 일이 이미 있으면 다시 넣지 않습니다. 학급에 남길 일이 아닌 이야기는 넘어갑니다.
- 끝나면 넣은 것을 한 줄씩(누구·무엇), 못 넣은 것은 까닭과 함께 알려 주세요.

[정리한 조각]
{pieces}

[선생님이 한 말 그대로]
{said}
"""


def said_about(doc: Doc, pieces: list) -> list:
    """원문 문단 가운데 이 조각들이 나온 문단만(두 글자씩 겹치는 정도로) — 가족·동료 이야기까지 학급 프로젝트에 보내지 않게."""
    raw = doc.body.split("## 원문", 1)[-1]
    paras = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    grams = lambda t: {t[i:i + 2] for t in [re.sub(r"\s+", "", t)] for i in range(len(t) - 1)}  # noqa: E731
    keep = set()
    for p in pieces:
        g = grams(p.title + p.get("내용"))
        score = [len(g & grams(x)) for x in paras]
        if score and max(score):
            keep.add(score.index(max(score)))
    return [paras[i] for i in sorted(keep)]


def class_text(doc: Doc) -> str:
    """학급 프로젝트에 보낼 글. 학생 조각이 없으면 빈 글."""
    pieces = [p for p in doc.pieces if p.kind == "학생"]
    if not pieces:
        return ""
    return CLASS_HANDOFF.format(date=doc.date, pieces="\n".join(f"- {p.title}: {p.get('내용')}" for p in pieces),
                                said="\n\n".join(said_about(doc, pieces)))


def send_class(text: str, title: str, fm=None) -> str:
    """그 프로젝트가 있는 창(매니저가 앎)에 새 대화로 보낸다. 결과 글을 돌려주고 못 보내면 RuntimeError."""
    if fm is None:
        sys.path.insert(0, str(FOREMAN.parent))
        import foreman as fm
    state = fm.call("GET", "/api/state")
    card = next((c for g in state.get("groups", []) for c in g.get("cards", [])
                 if any(p.get("name") == CLASS_PROJECT for p in (c.get("menu") or {}).get("projects", []))), None)
    if card is None:
        raise RuntimeError(f"매니저에서 '{CLASS_PROJECT}' 프로젝트가 있는 창을 못 찾음")
    if not card.get("hwnd"):
        card, why = fm.open_card(card, "", goto=False)
        if not card or why:
            raise RuntimeError(f"창을 못 엶 — {why}")
        state = fm.call("GET", "/api/state")
    seq = max([n.get("seq", 0) for n in state.get("log", [])] or [0])
    fm.call("POST", "/api/action", {"action": "new_chat", "key": card["key"], "hwnd": card["hwnd"], "text": text,
                                    "title": title, "project": CLASS_PROJECT})
    result = fm.wait_result(int(card["hwnd"]), seq, 180)
    if "첫 메시지를 보냈습니다" in result or result.startswith("⏳"):
        return f"{card.get('name')}: {result[:90]}"
    raise RuntimeError(f"{card.get('name')}: {result[:150]}")


def class_records(doc: Doc, stem: str, send=None, log=print) -> int:
    """학생 조각을 학급 프로젝트로. 못 보낸 것은 class_todo/ 에 남아 다음 실행 때 다시 — 실패 수."""
    todo = data_dir(SKILL, "class_todo")
    text = class_text(doc) if doc else ""
    if text:
        (todo / f"{stem}.txt").write_text(text, encoding="utf-8")
    fails = 0
    for f in sorted(todo.glob("*.txt")):
        try:
            log(f"  🧑‍🎓 학급 기록 → {(send or send_class)(f.read_text(encoding='utf-8'), f'{f.stem[:10]} 학급 기록')}")
            (todo / "done").mkdir(exist_ok=True)
            f.replace(todo / "done" / f.name)
        except Exception as exc:  # noqa: BLE001 — 매니저 꺼짐 등: 글은 남아 있다
            fails += 1
            log(f"  ❌ 학급 기록 못 보냄({str(exc)[:150]}) — {f.name} 은 남겨 두고 다음에 다시")
    return fails


# ---------- route 에서 못 넣은 것 — 남겨 두고 다시 ----------
# 녹음·제미나이 예약은 표와 화면을 보는 사람이 없으니, 시트·Notion 에 못 넣은 조각은 route_todo/ 에 두고 다음 실행 때 다시(ISSUE-015)

def retry_text(doc: Doc, pieces: list) -> str:
    """못 넣은 조각만 담은 작은 정리본 — parse 로 다시 읽힌다(날짜가 틀렸으면 손으로 고칠 수 있게 md)."""
    out = ["---", f"date: {doc.date}", "---", "## 조각"]
    for p in pieces:
        out.append(f"### [{p.kind}] {p.title}")
        out += [f"- {k}: {v}" for k, v in p.fields.items()]
    return "\n".join(out) + "\n"


def retry_outside(sheet=None, notion=None, log=print) -> int:
    """지난 route 에서 못 넣은 것을 다시 넣는다(다 들어가면 route_todo/done 으로). 그래도 못 넣은 수."""
    todo, fails = data_dir(SKILL, "route_todo"), 0
    for f in sorted(todo.glob("*.md")):
        failed: list = []
        try:
            doc = parse(f.read_text(encoding="utf-8-sig"))
            _, screen, _ = apply(doc, plan(doc), None, sheet or open_sheet, notion or open_notion,
                                 skip={"vault"}, failed=failed)
            for line in screen:
                log("  다시 " + line)
            fails += len(failed)
            if failed:
                f.write_text(retry_text(doc, [a.piece for a in failed]), encoding="utf-8")
            else:
                (todo / "done").mkdir(exist_ok=True)
                f.replace(todo / "done" / f.name)
        except (Exception, SystemExit) as exc:  # noqa: BLE001 — 깨진 파일 하나·겹친 실행이 새 기록 넣기를 막지 않게
            fails += 1
            log(f"  ❌ 못 넣었던 것을 다시 못 함({f.name}): {str(exc)[:120]}")
    return fails


def route(md: Path, source: str = "녹음", vault=None, sheet=None, notion=None, handoff=None, log=print, lessons=(), note: str = "", classroom=None) -> int:
    """하루 기록 md 한 장을 나눠 넣는다 — 일정은 시트, 업무·습관·독서는 Notion(업무·습관은 NOTION_UNTIL 까지), 일기는 daily 에만,
    개선은 ideas.json 을 여기서 바로, 볼트 몫은 옵시디언 작업자에게. 작업자에게 못 맡기면 볼트에 직접 쓴다(잃지 않음).
    실패 수를 돌려주고, md 는 inbox/done 으로 옮긴다(다시 apply 해도 겹치지 않게) — 못 넣은 조각은 route_todo/ 에 남는다."""
    doc = parse(md.read_text(encoding="utf-8-sig"), (DATE_RE.search(md.stem) or [""])[0])
    acts = plan(doc)
    sheet, notion = sheet or open_sheet, notion or open_notion
    fails = retry_outside(sheet, notion, log)  # 지난번에 못 넣은 것부터
    failed: list = []
    sent, screen, new_fails = apply(doc, acts, None, sheet, notion, skip={"vault"}, failed=failed)
    fails += new_fails
    for line in screen:
        log("  " + line)
    if failed:
        keep = data_dir(SKILL, "route_todo") / f"{md.stem}-{doc.digest}.md"
        keep.write_text(retry_text(doc, [a.piece for a in failed]), encoding="utf-8")
        log(f"  ↻ {len(failed)}건은 다음 실행 때 다시 넣음 — 남겨 둔 파일: {keep} (날짜가 틀렸으면 이 파일을 고치세요)")
    fails += (classroom or class_records)(doc, md.stem, log=log)
    try:
        who = (handoff or handoff_vault)(md, doc, acts, source, **({"lessons": lessons, "note": note} if lessons else {}))
        log(f"  ✉ 볼트 몫 → 옵시디언 작업자 {who} (daily/{doc.date}.md·새 노트, 끝나면 볼트에 올라옴)")
    except Exception as exc:  # noqa: BLE001 — 현황판 없는 PC 등: 예전처럼 볼트에 직접
        log(f"  작업자에게 못 맡김({str(exc)[:120]}) — 볼트에 직접 씀" + (" (수업 반성은 못 맡김)" if lessons else ""))
        try:
            v = vault or vault_path()
            _, vs, vf = apply(doc, [a for a in acts if a.dest == "vault-note"], v, before=sent)
            fails += vf
            for line in vs:
                log("  " + line)
        except (Exception, SystemExit) as exc2:  # noqa: BLE001
            fails += 1
            log(f"  ❌ 볼트에도 못 씀: {str(exc2)[:120]} — {md.name} 는 inbox 에 남김(python intake.py apply)")
            return fails
    if md.parent.name == "inbox":
        (md.parent / "done").mkdir(exist_ok=True)
        md.replace(md.parent / "done" / md.name)
    return fails


# ---------- 명령 ----------

def downloads_dir() -> Path:
    raw = os.environ.get("DOWNLOADS", "").strip()  # .env 의 PERSONAL_DAILY_INTAKE__DOWNLOADS (다운로드 폴더를 옮겼을 때)
    return Path(os.path.expandvars(raw)) if raw else Path.home() / "Downloads"


def collect_downloads(downloads: Path, inbox: Path, archive: Path, keep: bool = False) -> list[str]:
    """북마클릿이 받은 파일을 가져온다: 하루기록-*.md → inbox, gemini-*.json → 대화 보관 폴더. 가져온 이름들.
    keep=True(교사가 정한 DROP 폴더, 예: 구글 드라이브 노트)면 원본은 두고 복사만, 이미 가져온 이름은 건너뜀."""
    moved = []
    for pattern, dest in (("하루기록-*.md", inbox), ("gemini-*.json", archive)):
        for f in sorted(downloads.glob(pattern)) if downloads.is_dir() else []:
            dest.mkdir(parents=True, exist_ok=True)
            name = f.name[len("하루기록-"):] if f.name.startswith("하루기록-") else f.name
            target, n = dest / name, 2
            if keep:
                if target.exists() or (dest / "done" / name).exists():
                    continue
                shutil.copy2(f, target)
                moved.append(target.name)
                continue
            while target.exists() or (dest / "done" / target.name).exists():  # 같은 날 두 번째 기록
                target, n = dest / f"{Path(name).stem}-{n}{Path(name).suffix}", n + 1
            f.replace(target)
            moved.append(target.name)
    return moved


def drop_dirs() -> list[Path]:
    """북마클릿 파일을 찾을 곳: 다운로드 폴더 + (있으면) .env PERSONAL_DAILY_INTAKE__DROP 폴더(예: 구글 드라이브 노트 폴더)."""
    out = [downloads_dir()]
    raw = os.environ.get("DROP", "").strip()
    if raw:
        out.append(Path(os.path.expandvars(raw)))
    return out


def gem_instructions() -> str:
    """gem_prompt.md 의 상자 안 지침(제미나이 스킬과 같은 글)."""
    t = (SKILL_DIR / "gem_prompt.md").read_text(encoding="utf-8")
    return t.split("````text", 1)[1].rsplit("````", 1)[0].strip()


def conversation_text(data: dict) -> str:
    """내보낸 대화 json → 선생님이 한 말만(제미나이 답은 원문이 아니므로 뺀다)."""
    parts = [f"# {data.get('title', '대화')}"]
    for i, t in enumerate(data.get("turns", []), 1):
        if (t.get("user") or "").strip():
            parts.append(f"## 내가 한 말 {i}\n{t['user'].strip()}")
    return "\n\n".join(parts) + "\n"


def extract_md(answer: str) -> str:
    """Gemini 답에서 정리본 md 만(코드 상자를 벗김)."""
    m = re.search(r"```(?:markdown|md)?\s*\n(---\s*\n.*?)```", answer, re.S)
    text = m.group(1) if m else answer
    i = text.find("---")
    return text[i:].strip() + "\n" if i != -1 else ""


def gemini_answer(f: Path, prompt: str, cli=None, web=None) -> str:
    """글 파일 하나와 지침 → Gemini 답. CLI 가 안 되면(하루 한도 참 등) 제미나이 웹 전용 크롬(창 안 뜸)으로."""
    if cli is None:
        sys.path.insert(0, str(SKILLS / "util-notebooklm"))
        from nlm import gemini_ask
        cli = lambda a, b: gemini_ask(a, b)[0]  # noqa: E731
    try:
        return cli(f, prompt)
    except Exception as exc:  # noqa: BLE001 — 12-24 첫 자동 실행이 한도로 멈춤(CLI 글에는 '코드 3221226505' 만 나옴)
        if web is None:
            sys.path.insert(0, str(SKILLS / "util-chrome-profiles"))
            import gemini_web
            account = os.environ.get("GEMINI_WEB_ACCOUNT", "").strip() or "262a160"   # docs/knowhow/specialists.md 의 제미나이 웹 계정
            web = lambda t: gemini_web.ask(account, [], t, timeout=180)  # noqa: E731
        print(f"  Gemini CLI 안 됨({str(exc)[:60]}) — 제미나이 웹으로")
        return web(prompt.replace("파일 @{file} 은", "맨 아래 [글] 은") + "\n\n[글]\n" + f.read_text(encoding="utf-8"))


def local_day(stamp: str) -> str:
    """내보낸 시각 → 이 PC 의 날짜(북마클릿은 UTC 를 적음 — 한국 아침 9시 전이면 하루 앞, ISSUE-017). 못 읽으면 빈 글."""
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().date().isoformat()
    except ValueError:
        return ""


def convert(src: Path, inbox: Path, archive: Path, ask=None) -> Path:
    """지난 Gemini 대화 json 을 제미나이 스킬과 같은 지침으로 다시 정리해 inbox 에 md 로. ask(파일, 지침) → 답."""
    data = json.loads(src.read_text(encoding="utf-8"))
    exported = local_day(data.get("exported") or "") or date.today().isoformat()
    body = archive / "convert" / (src.stem + ".md")
    body.parent.mkdir(parents=True, exist_ok=True)
    body.write_text(conversation_text(data), encoding="utf-8")
    prompt = (gem_instructions() + "\n\n[이번 일] 파일 @{file} 은 선생님이 그날 제미나이에게 한 말을 모은 것이다(받아쓴 글로 본다). "
              f"위 형식의 md 한 장으로만 답하라. 기록 날짜(date)는 글에서 알 수 있으면 그 날짜, 모르면 {exported} 로 두고 "
              "'확인 필요'에 '날짜 확인'을 적어라. 가족·돈·휴직·건강·동료 이야기는 조각에 깨달음만 쓰고 사정은 원문에만 두며, "
              "그래도 사정이 드러나면 '민감: 예'. 요지는 원문의 사실과 어긋나면 안 된다. "
              "'원문' 절에는 파일의 '내가 한 말' 글을 그대로 옮긴다.")
    if ask is None:
        ask = gemini_answer
    md = extract_md(ask(body, prompt))
    said = "\n\n".join(t["user"].strip() for t in data.get("turns", []) if (t.get("user") or "").strip())
    head, cut, _ = md.partition("\n## 원문")
    if said and cut:  # AI 가 옮기며 글자를 바꾼다(12-24 '아닌 거 같은데'→'아닌 q런') — 원문은 늘 내가 한 말 그대로
        md = f"{head}\n## 원문\n{said}\n"
    doc = parse(md)  # 날짜·조각이 없으면 여기서 멈춤
    if not doc.pieces:
        raise SystemExit(f"{src.name}: 조각을 하나도 못 받았어요 — 다시 해 보거나 손으로 고치세요.")
    inbox.mkdir(parents=True, exist_ok=True)
    out, n = inbox / f"{doc.date}.md", 2
    while out.exists() or (inbox / "done" / out.name).exists():
        out, n = inbox / f"{doc.date}-{n}.md", n + 1
    out.write_text(md, encoding="utf-8")
    archive.mkdir(parents=True, exist_ok=True)
    if src.parent != archive:  # 다운로드 폴더 것은 옮기고, 그 밖(교사 폴더)은 복사만
        (src.replace if src.parent == downloads_dir() else lambda t: shutil.copy2(src, t))(archive / src.name)
    return out


PICK = """파일 @{file} 은 선생님이 제미나이에 한 말을 대화마다 '## 대화 N' 으로 나눈 것이다. 그날 있었던 일·느낀 것·생각을
혼자 털어놓은 대화의 번호만 고른다. 검색·기술 질문·문서나 그림을 시킨 대화는 뺀다. 번호만 쉼표로 답하라(예: 1,3). 없으면 0."""


def pick_talks(chats: list, work: Path, ask) -> list:
    """제미나이 대화 가운데 '떠들어 둔 것'만(질문·시킨 일은 뺌)."""
    f = work / "pick.md"
    f.write_text("\n\n".join(f"## 대화 {i}\n" + "\n".join(t[:400] for t in c["turns"]) for i, c in enumerate(chats, 1)),
                 encoding="utf-8")
    answer = ask(f, PICK).strip().strip("`").strip()
    if not re.fullmatch(r"[\d,\s]+", answer):
        raise RuntimeError(f"떠들어 둔 대화 고르기 답이 번호가 아님: {answer[:80]}")
    nums = {int(n) for n in re.findall(r"\d+", answer)}
    return [c for i, c in enumerate(chats, 1) if i in nums and spoken(c["turns"])]


def spoken(turns: list) -> bool:
    """말로 한 글인가 — 붙여 넣은 명령·오류·주소는 한글이 적다(12-24 git 화면 붙인 것을 AI 가 하루 기록으로 고름)."""
    text = "".join(turns)
    letters = re.findall(r"[A-Za-z가-힣]", text)
    return len(letters) >= 30 and sum(c >= "가" for c in letters) / len(letters) > 0.7


def gemini(log=print, wait: bool = False) -> int:
    """제미나이에 말해 둔 새 대화를 조용히 읽어 하루 기록 한 장으로 → route."""
    import gemini_chats as g
    base, day = data_dir(SKILL), date.today().isoformat()
    state = base / "gemini_state.json"
    known = json.loads(state.read_text(encoding="utf-8")) if state.is_file() else {}
    if wait:
        g.wait_idle(log)
    with g.QuietGemini(os.environ.get("CHROME_PROFILE", "").strip() or "Default") as page:
        listed = page.chats()
        first = not known
        if first:  # 처음: 지금 있는 것은 예전 대화로 두고 다음부터 — 맨 위 하나만 읽는다(ISSUE-020)
            known = {cid: None for cid, _ in listed[1:]}
        chats = g.fresh_chats(listed[:1] if first else listed, page.read, known, log)
    log(f"  제미나이 새 대화 {len(chats)}개(목록 {len(listed)}개, 앞으로 나와 되돌린 것 {page.stolen}번)")
    if not listed:
        raise RuntimeError("제미나이 최근 대화 목록을 못 읽음(로그인 풀림·화면 바뀜?)")
    talks = pick_talks(chats, base, gemini_answer) if chats else []
    if talks:
        src = base / "gemini" / f"gemini-{day}-{datetime.now():%H%M}-말해둔것.json"
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text(json.dumps({"source": "gemini", "title": f"{day} 말해 둔 것", "exported": day,
                                   "turns": [{"user": t, "model": ""} for c in reversed(talks) for t in c["turns"]]},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
        md = convert(src, base / "inbox", base / "gemini")
        fails = route(md, source="제미나이", log=log)
    else:
        fails = retry_outside(log=log)
        log("  새로 말해 둔 것이 없음")
    state.write_text(json.dumps(known, ensure_ascii=False), encoding="utf-8")   # 끝까지 간 뒤에만 — 도중에 멈추면 다시 읽게
    return fails


def bookmarklet() -> str:
    """gemini_bookmarklet.js → 즐겨찾기 주소(javascript:…) 한 줄."""
    js = (SKILL_DIR / "gemini_bookmarklet.js").read_text(encoding="utf-8")
    js = re.sub(r"/\*.*?\*/", " ", js, flags=re.S)
    js = " ".join(line.strip() for line in js.splitlines() if line.strip())
    # 한글은 \uXXXX 로 — 클립보드·콘솔 인코딩을 거치며 깨지지 않게(2026-11-28 붙여 넣으니 끝부분이 깨짐). 한글은 문자열 안에만 있다
    js = "".join(c if ord(c) < 128 else _u_escape(c) for c in js)
    return "javascript:" + js.replace("%", "%25").replace("#", "%23")


def _u_escape(c: str) -> str:
    b = c.encode("utf-16-be")
    return "".join(f"\\u{int.from_bytes(b[i:i + 2], 'big'):04x}" for i in range(0, len(b), 2))


def find_input(arg: str | None) -> Path:
    if arg:
        return Path(arg)
    inbox = data_dir(SKILL, "inbox")
    dl = downloads_dir()
    moved = [n for d in drop_dirs() for n in collect_downloads(d, inbox, data_dir(SKILL, "gemini"), keep=d != dl)]
    if moved:
        print(f"다운로드 폴더에서 옮김: {', '.join(moved)}")
    files = sorted(inbox.glob("*.md"), key=lambda f: f.stat().st_mtime)
    if not files:
        raise SystemExit(f"넣을 파일이 없어요 — 제미나이 정리본을 {inbox} 에 .md 로 저장하세요.")
    return files[-1]


def obsidian_open_vault() -> Path | None:
    """이 PC 의 Obsidian 이 연 볼트(%APPDATA%/obsidian/obsidian.json) 중 PKM_Rules 가 있는 것."""
    try:
        vaults = json.loads((Path(os.environ.get("APPDATA", "")) / "obsidian" / "obsidian.json").read_text(encoding="utf-8"))["vaults"]
    except (OSError, ValueError, KeyError):
        return None
    paths = [Path(x["path"]) for x in sorted(vaults.values(), key=lambda x: (not x.get("open"), -x.get("ts", 0)))
             if x.get("path") and (Path(x["path"]) / "PKM_Rules").is_dir()]
    return paths[0] if paths else None


def vault_path() -> Path:
    # 이 스킬 전용 VAULT(PERSONAL_DAILY_INTAKE__VAULT)가 없으면 옵시디언 스킬의 값을 빌린다
    raw = os.environ.get("VAULT") or env_values("personal-obsidansystem-main").get("VAULT", "")
    v = Path(os.path.expandvars(raw.strip())) if raw.strip() else None
    if not v or not (v / "PKM_Rules").is_dir():
        v = obsidian_open_vault()  # PC 마다 볼트 자리가 다름(.env 값은 다른 PC 경로일 수 있음)
    if not v:
        raise SystemExit("볼트 경로를 모르겠어요 — 중앙 .env 의 PERSONAL_OBSIDANSYSTEM_MAIN__VAULT 를 확인하세요.")
    return v


def show_ideas(path: Path, done: str = "", show_all: bool = False) -> int:
    """개선 아이디어 목록. --done 번호면 '옮김'으로 표시. 민감 아이디어는 제목을 가린다."""
    ideas = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    marks = {int(x) for x in re.findall(r"\d+", done)}
    for x in ideas:
        if x["no"] in marks:
            x["status"] = "moved"
    if marks:
        path.write_text(json.dumps(ideas, ensure_ascii=False, indent=1), encoding="utf-8")
    rows = [x for x in ideas if show_all or x["status"] == "new"]
    if not rows:
        print("옮길 개선 아이디어가 없어요.")
        return 0
    print("| 번호 | 날짜 | 대상 | 아이디어 | 상태 |\n|---|---|---|---|---|")
    for x in rows:
        title = "(민감 — 제목 숨김)" if x.get("sensitive") else x["title"]
        print(f"| {x['no']} | {x['date']} | {x['target']} | {title} | {'옮김' if x['status'] == 'moved' else '새것'} |")
    return 0


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="하루 기록을 갈래별로 나눠 넣기")
    ap.add_argument("cmd", choices=["plan", "apply", "route", "ideas", "bookmarklet", "convert", "notion", "gemini", "schedule"])
    ap.add_argument("--time", default="12:40,16:20", help="schedule: 매일 gemini 를 돌릴 시각(쉼표로 여럿)")
    ap.add_argument("--lesson", action="append", default=[], help="route: 반성을 맡길 수업 전사본(여러 번)")
    ap.add_argument("--note", default="", help="route: 그 수업에 대해 선생님이 알려 준 사실")
    ap.add_argument("--quiet", action="store_true", help="gemini 예약 실행용 — 손을 뗐을 때 열고 log.txt 에 적음")
    ap.add_argument("file", nargs="?")
    ap.add_argument("files", nargs="*", help="convert: 여러 json")
    ap.add_argument("--skip", default="", help="쉼표로: sheet,notion")
    ap.add_argument("--done", default="", help="ideas: ISSUES 에 옮긴 번호(쉼표로)")
    ap.add_argument("--all", action="store_true", help="ideas: 옮긴 것도 보기")
    a = ap.parse_args(argv)
    if a.cmd == "ideas":
        return show_ideas(data_dir(SKILL) / "ideas.json", a.done, a.all)
    if a.cmd == "schedule":
        import subprocess
        py = sys.executable.replace("python.exe", "pythonw.exe")
        return max(subprocess.run(["schtasks", "/Create", "/F", "/SC", "DAILY", "/ST", t, "/TN", rf"my-skills\제미나이 하루 기록 {t.replace(':', '')}",
                                   "/TR", f'"{py}" "{Path(__file__).resolve()}" gemini --quiet']).returncode for t in a.time.split(","))
    if a.cmd == "gemini":
        load_env()
        def log(msg):
            if not a.quiet:
                return print(msg)
            with open(data_dir(SKILL) / "log.txt", "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M} {msg}\n")
        try:
            return 1 if gemini(log, wait=a.quiet) else 0
        except Exception as exc:  # noqa: BLE001
            log(f"  ❌ 제미나이 읽기 멈춤: {type(exc).__name__}: {str(exc)[:200]} — 다음에 다시")
            return 1
    if a.cmd == "notion":
        load_env()
        return show_notion()
    if a.cmd == "convert":
        load_env()
        inbox, archive = data_dir(SKILL, "inbox"), data_dir(SKILL, "gemini")
        srcs = [Path(x) for x in ([a.file] if a.file else []) + a.files]
        if not srcs:  # 안 주면: 다운로드·DROP 폴더와 보관 폴더에서 아직 안 바꾼 gemini-*.json
            done = {p.stem for p in (archive / "convert").glob("*.md")} if (archive / "convert").is_dir() else set()
            srcs = [p for d in drop_dirs() + [archive] if d.is_dir() for p in sorted(d.glob("gemini-*.json"))
                    if p.stem not in done]
        if not srcs:
            print("바꿀 Gemini 대화(json)가 없어요.")
            return 1
        for s in srcs:
            out = convert(s, inbox, archive)
            print(f"✅ {s.name[:50]} → inbox\\{out.name}")
        print("이제 python intake.py plan <파일> 로 표를 보고 apply 하세요(날짜가 '확인 필요'면 md 의 date 를 고친 뒤).")
        return 0
    if a.cmd == "bookmarklet":
        url = bookmarklet()
        try:
            import subprocess
            subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $input"],
                           input=url, text=True, encoding="utf-8", check=True)
            print("즐겨찾기 주소를 클립보드에 넣었어요 — Chrome 즐겨찾기 추가 → 이름 '제미나이 내보내기', URL 칸에 붙여 넣기.")
        except (OSError, subprocess.CalledProcessError):
            print(url)
        return 0
    load_env()
    src = find_input(a.file)
    m = DATE_RE.search(src.stem)
    raw = src.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp949")  # 메모장 옛 저장 방식(ANSI)
    doc = parse(text, m.group(0) if m else "")
    acts = plan(doc)
    print(f"입력: {src.name}")
    print(table(doc, acts))
    if a.cmd == "plan":
        print("\n아무것도 바꾸지 않았어요. 표가 맞으면 apply(볼트까지 직접) 또는 route(볼트는 옵시디언 작업자에게)로 넣습니다.")
        return 0
    if a.cmd == "route":
        fails = route(src, source="제미나이", lessons=a.lesson, note=a.note)
        return 1 if fails else 0
    skip = {s.strip() for s in a.skip.split(",") if s.strip()}
    _, screen, fails = apply(doc, acts, vault_path(), open_sheet, open_notion, skip)
    print("\n" + "\n".join(screen))
    if fails:
        print(f"\n실패 {fails}건 — 고친 뒤 다시 apply 하면 이미 넣은 것은 건너뜁니다.")
        return 1
    if src.parent == data_dir(SKILL) / "inbox":
        done = src.parent / "done"
        done.mkdir(exist_ok=True)
        src.replace(done / src.name)
        print(f"\n입력 파일을 inbox\\done 으로 옮겼어요. 볼트 파일은 Obsidian Git 자동 백업이 올립니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
