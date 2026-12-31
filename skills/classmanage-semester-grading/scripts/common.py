"""학기말 성적처리 공용 도구: 학기 범위, 작업 폴더, 학생 명단, Supabase 읽기, 학생별 글 묶음 읽기.

개인정보(학생 이름·기록·평어)는 data_dir() 아래 작업 폴더에만 쓴다. 이 파일에는 학생 정보가 없다.
표준 라이브러리만 쓴다(나이스 연결만 websocket-client 필요 — neis_grading.py).
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = "classmanage-semester-grading"
sys.path.insert(0, str(next(p / "_shared" for p in HERE.parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir, env_values, load_env  # noqa: E402

if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

PREFIX = SKILL.upper().replace("-", "_") + "__"
SUBJECTS = ["국어", "도덕", "사회", "수학", "과학", "체육", "음악", "미술", "영어", "실과", "창체"]
LEVELS = ["매우잘함", "잘함", "보통", "노력요함", "미응시"]


def setting(key: str, default: str | None = None) -> str | None:
    """스킬 전용 설정(CLASSMANAGE_SEMESTER_GRADING__KEY). 없으면 default."""
    values = env_values(SKILL)
    return os.environ.get(PREFIX + key) or values.get(PREFIX + key) or values.get(key) or default


# ─────────────────────────── 학기 ───────────────────────────
def current_term(today: date | None = None) -> str:
    """'2026-2' 형식. 3~7월은 1학기, 8월~다음 해 2월은 2학기."""
    today = today or date.today()
    if 3 <= today.month <= 7:
        return f"{today.year}-1"
    return f"{today.year if today.month >= 8 else today.year - 1}-2"


def term_range(term: str) -> tuple[str, str]:
    """학기의 날짜 범위(YYYY-MM-DD, 양 끝 포함). 설정 START/END 가 있으면 그것을 쓴다."""
    m = re.fullmatch(r"(\d{4})-([12])", term.strip())
    if not m:
        raise ValueError(f"학기는 '2026-2' 처럼 적어 주세요: {term!r}")
    year, sem = int(m.group(1)), m.group(2)
    start, end = (f"{year}-03-01", f"{year}-07-31") if sem == "1" else (f"{year}-08-01", f"{year + 1}-02-28")
    return setting(f"TERM_{sem}_START", start), setting(f"TERM_{sem}_END", end)


def term_label(term: str) -> str:
    y, s = term.split("-")
    return f"{y}학년도 {s}학기"


def resolve_term(arg: str | None) -> str:
    return arg or setting("TERM") or current_term()


def onedrive_data_root() -> Path | None:
    """OneDrive '95. 개인\\my-skills-data' — 학생 명단과 같은 곳. PC·Windows 계정이 달라도 같은 OneDrive 면 같은 폴더."""
    for var in ("OneDriveCommercial", "OneDrive"):
        base = os.environ.get(var)
        if base and (Path(base) / "95. 개인").is_dir():
            return Path(base) / "95. 개인" / "my-skills-data"
    return None


def work_root() -> Path:
    """학기 작업 폴더의 뿌리. 설정 WORK_DIR > OneDrive 95. 개인\\my-skills-data\\<스킬> > 내 문서\\my-skills-data\\<스킬>.
    (교사 결정 2026-12-02: 성적처리 자료는 OneDrive 에 — 다른 PC·계정에서도 이어서 하도록.)
    CD 목록 캐시·나이스 탭 번호처럼 그 PC 에만 맞는 것은 data_dir() 에 둔다."""
    custom = setting("WORK_DIR")
    if custom:
        return Path(os.path.expandvars(custom))
    od = onedrive_data_root()
    return od / SKILL if od else data_dir(SKILL, create=False)


def shared_dirs(skill: str) -> list[Path]:
    """다른 스킬의 데이터 폴더 후보(OneDrive 쪽 먼저, 그다음 이 PC)."""
    od = onedrive_data_root()
    return ([od / skill] if od else []) + [data_dir(skill, create=False)]


def work_dir(term: str, *sub: str) -> Path:
    """<work_root>/<학기>/... (없으면 만든다)"""
    path = work_root().joinpath(term, *sub)
    path.mkdir(parents=True, exist_ok=True)
    return path


# ─────────────────────────── 학생 명단 ───────────────────────────
def roster_candidates() -> list[Path]:
    out = []
    env = setting("ROSTER")
    if env:
        out.append(Path(os.path.expandvars(env)))
    for var in ("OneDriveCommercial", "OneDrive"):
        base = os.environ.get(var)
        if base:
            out.append(Path(base) / "95. 개인" / "my-skills-data" / "teacherlesson-assistant" / "학생명단.csv")
    out.append(data_dir("teacherlesson-assistant", create=False) / "학생명단.csv")
    out.append(data_dir(SKILL, create=False) / "학생명단.csv")
    return out


def load_roster(path: Path | None = None) -> list[dict]:
    """[{no: 1, name: '…'}] (번호순). 열 `번호,이름` CSV. 없으면 빈 목록."""
    for p in ([path] if path else roster_candidates()):
        if p and p.is_file():
            text = p.read_text(encoding="utf-8-sig")
            rows = []
            for r in csv.DictReader(io.StringIO(text)):
                name = (r.get("이름") or r.get("성명") or "").strip()
                no = (r.get("번호") or "").strip()
                if name:
                    rows.append({"no": int(no) if no.isdigit() else len(rows) + 1, "name": name})
            return sorted(rows, key=lambda r: r["no"])
    return []


_SPLIT = re.compile(r"[,\s/·;|\[\]\"'()]+")
_NAME_LIKE = re.compile(r"[가-힣]{2,}|[A-Za-z]{2,}")


def clean_name(text: str) -> str:
    """나이스 그리드 이름 '홍길동(전입학)' → '홍길동'."""
    return re.sub(r"\(.*?\)", "", str(text or "")).strip()


def shared_note(rec: dict) -> str:
    """여러 학생 이름이 적힌 관찰 기록 뒤에 붙이는 경고(ISSUE-005)."""
    return " (여러 학생 함께 — 누구의 행동인지 확인)" if rec.get("shared") else ""


def names_in(field, roster_names: list[str]) -> list[str]:
    """class-manage 이름 칸(여러 명이 섞여 있을 수 있음)에서 명단에 있는 이름만 찾는다.

    토막이 명단 이름과 같아야 인정한다(두 글자 이름이 세 글자 이름 안에 들어가 잘못 잡히지 않게).
    명단이 없으면 토막을 그대로 돌려준다.
    """
    tokens = _name_tokens(field)
    if not roster_names:
        return list(dict.fromkeys(tokens))
    found = [t for t in tokens if t in roster_names]
    return list(dict.fromkeys(found))


def has_other_name(field, roster_names: list[str]) -> bool:
    """이름 칸에 명단에 없는 이름(전출생 등)이 있는가. 두 글자 이상인 한글·영문 토막만 이름으로 본다(번호·'번' 은 아님)."""
    return any(t not in roster_names and _NAME_LIKE.fullmatch(t) for t in _name_tokens(field))


def _name_tokens(field) -> list[str]:
    """이름 칸을 토막으로 나눈다(번호와 '학생' 은 뗌)."""
    if field is None:
        return []
    if isinstance(field, list):
        tokens = [str(t).strip() for t in field]
    else:
        raw = str(field).strip()
        try:
            parsed = json.loads(raw) if raw.startswith("[") else None
        except ValueError:
            parsed = None
        tokens = [str(t).strip() for t in parsed] if isinstance(parsed, list) else _SPLIT.split(raw)
    tokens = [re.sub(r"^\d+번?|학생$", "", t).strip() for t in tokens]
    return [t for t in tokens if t]


# ─────────────────────────── Supabase (읽기 전용) ───────────────────────────
class Supa:
    """service role 키로 표를 읽기만 한다. 쓰기 함수는 일부러 두지 않았다."""

    def __init__(self):
        load_env()
        v = env_values(SKILL)
        self.url = (os.environ.get("SUPABASE_URL") or v.get("SUPABASE_URL") or v.get("NEXT_PUBLIC_SUPABASE_URL") or "").rstrip("/")
        key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or v.get("SUPABASE_SERVICE_ROLE_KEY")
        if not self.url or not key:
            raise SystemExit("중앙 .env 에 SUPABASE_URL 과 SUPABASE_SERVICE_ROLE_KEY 가 필요합니다.")
        self.headers = {"apikey": key, "Authorization": f"Bearer {key}"}
        try:  # 학교망 인증서(가로채기 프록시) 대비 — 있으면 쓴다
            import truststore  # type: ignore
            truststore.inject_into_ssl()
        except Exception:
            pass

    def get(self, table: str, select: str = "*", page: int = 1000, **filters) -> list[dict]:
        """모든 행을 페이지로 나눠 읽는다. filters 는 PostgREST 형식(예: 날짜='gte.2026-08-01')."""
        out: list[dict] = []
        offset = 0
        while True:
            params = {"select": select, "limit": str(page), "offset": str(offset), **filters}
            q = urllib.parse.urlencode(params, safe="*,.():")
            req = urllib.request.Request(f"{self.url}/rest/v1/{urllib.parse.quote(table)}?{q}", headers=self.headers)
            with urllib.request.urlopen(req, timeout=60) as r:
                rows = json.loads(r.read().decode("utf-8"))
            out += rows
            if len(rows) < page:
                return out
            offset += page


# ─────────────────────────── 학생별 글 묶음 읽기 ───────────────────────────
SKIP_HEADINGS = ("작성 기준", "참고", "메모", "추정 방식", "요약", "목차")
CONFIRM_MARK = "[확인]"  # 교사가 근거와 대조해 확인한 글 — 이 표시가 있는 글만 나이스에 들어간다
_BLOCK = re.compile(r"^\s*\*\*\s*(\d{1,2})\s*[.)]\s*([^*]+?)\s*\*\*\s*(.*)$")
_HEADING = re.compile(r"^(#{1,4})\s+(.*)$")


def _row_cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_blocks(text: str, default_section: str = "", keep_lines: bool = False) -> list[dict]:
    """학생별 글이 든 마크다운을 읽는다.

    알아듣는 모양
      **1. 홍길동**            (다음 줄부터 빈 줄·다음 학생·제목 전까지가 글)
      | 1 | 홍길동 | 글 |      (표: 마지막 칸이 글)
      | 1 | 홍길동 | 수정 | 글 | (1학기 수정안 표: '유지'면 건너뜀)
    '작성 기준', '교사 참고' 같은 제목 아래 내용은 나이스로 가면 안 되므로 읽지 않는다.
    머리 줄(**1. 홍길동** [확인])이나 표 줄에 [확인] 이 있으면 confirmed=True.
    돌려주는 것: [{section, path, no, name, text, line, confirmed}]
    """
    out: list[dict] = []
    heads: dict[int, str] = {}
    skipping = False
    cur: dict | None = None

    def close():
        nonlocal cur
        if cur is not None:
            # keep_lines: 줄바꿈을 지킨다 — 나이스 창체 글은 자율 문장과 '(동아리명) …' 줄을 줄바꿈으로 나눈다
            # (2026-12-03). 공백으로 합치면 read 로 받은 md 를 고쳐 다시 넣을 때 줄바꿈이 사라진다.
            lines = [re.sub(r"\s+", " ", x).strip() for x in cur.pop("_lines")]
            cur["text"] = ("\n" if keep_lines else " ").join(x for x in lines if x)
            if cur["text"]:
                out.append(cur)
            cur = None

    for i, line in enumerate(text.splitlines(), 1):
        h = _HEADING.match(line)
        if h:
            close()
            level = len(h.group(1))
            title = re.sub(r"[✅⏸❌🔵📌]+.*$", "", h.group(2)).strip()
            heads = {k: v for k, v in heads.items() if k < level}
            heads[level] = title
            skipping = any(s in title for s in SKIP_HEADINGS)
            continue
        if skipping:
            if line.strip() == "---":  # '작성 기준' 같은 머리말은 가로줄에서 끝난 것으로 본다
                skipping = False
                heads.pop(max(heads), None)
            continue
        section = heads[max(heads)] if heads else default_section
        path = " > ".join(heads[k] for k in sorted(heads))
        confirmed = CONFIRM_MARK in line
        b = _BLOCK.match(line.replace(CONFIRM_MARK, ""))
        if b:
            close()
            cur = {"section": section, "path": path, "no": int(b.group(1)), "name": clean_name(b.group(2)),
                   "_lines": [b.group(3)] if b.group(3).strip() else [], "line": i, "confirmed": confirmed}
            continue
        if line.strip().startswith("|"):
            close()
            cells = [c for c in _row_cells(line.replace(CONFIRM_MARK, "")) ]
            if len(cells) >= 3 and cells[0].isdigit():
                status = cells[2].replace("*", "").strip() if len(cells) >= 4 else ""
                if status == "유지":  # 1학기 수정안의 '원본 유지' — 고칠 글은 없지만 빠진 학생은 아님
                    out.append({"section": section, "path": path, "no": int(cells[0]), "name": clean_name(cells[1]),
                                "text": "", "keep": True, "line": i})
                    continue
                body = cells[-1]
                if body and body not in ("수정", "유지"):
                    out.append({"section": section, "path": path, "no": int(cells[0]), "name": clean_name(cells[1]),
                                "text": body, "line": i, "confirmed": confirmed})
            continue
        if cur is not None:
            if line.strip() in ("", "---") and cur["_lines"]:
                close()
            elif line.strip() and line.strip() != "---":
                cur["_lines"].append(line.strip())
    close()
    return out


TEXT_SUBJECTS = ("국어", "도덕", "사회", "수학", "과학", "체육", "음악", "미술", "영어", "실과")


def subject_in(*texts: str) -> str | None:
    """제목·파일 이름에서 과목 하나를 찾는다(정확히 같은 제목 우선, 여러 과목이 섞여 있으면 None)."""
    for t in texts:
        if t and t.strip() in TEXT_SUBJECTS:
            return t.strip()
    for t in texts:
        t = re.sub(r"교과학습발달상황|교과", "", t or "")  # '교과학습' 안의 '과학'을 과목으로 잡지 않게
        found = [s for s in TEXT_SUBJECTS if s in t]
        if len(found) == 1:
            return found[0]
    return None


def neis_size(text: str) -> tuple[int, int]:
    """(글자 수, 나이스 바이트 수). 나이스는 한글 1자를 3바이트, 영문·숫자·공백·문장부호를 1바이트로 센다."""
    return len(text), len(text.encode("utf-8"))


def write_json(path: Path, value) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)
    return path


def read_json(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
