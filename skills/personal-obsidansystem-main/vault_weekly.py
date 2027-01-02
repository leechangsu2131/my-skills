"""옵시디언 볼트 주간 점검 — 매주 일요일 밤 한 장(`daily/주간/YYYY-Www.md`)을 만들어 볼트에 올린다.

    python vault_weekly.py run [--week YYYY-Www] [--vault <경로>] [--quiet] [--no-ai]
    python vault_weekly.py run --dry-run [--week YYYY-Www] [--vault <경로>] [--no-ai]
    python vault_weekly.py schedule [--print]

동작
- 볼트 점검(깨진 링크, 외톨이 노트, 위키 미반영 Clippings, 미연결 knowledge/sources,
  규칙 문서의 옛 판 번호, 00_Inbox 14일 초과)은 프로그램이 직접 센다.
- 1~3번(되풀이된 것·승격 후보·다시 꺼내 본 옛 메모)만 Gemini CLI(`util-notebooklm/nlm.py` 의 `gemini_ask`)에 맡긴다.
  보내기 전에 비밀값 모양을 `[비밀값 가림]` 으로 바꾸고, 돌아온 줄의 근거 링크는 프로그램이 다시 확인한다.
- 민감(`민감: true`) 일기는 1~2번 재료로 읽되 만든 장에도 `민감: true` 를 단다.
  3번(다시 꺼내 본 옛 메모)에는 `민감: true` 노트를 절대 넣지 않으며, 한 번 나온 노트는 90일 동안 다시 꺼내지 않는다.
- 기존 노트를 고치거나 옮기거나 지우지 않는다. 그 주 파일이 이미 있으면 덮어쓰지 않는다.
- 볼트 폴더에서 직접 커밋하거나 브랜치를 바꾸지 않고 임시 `git worktree` 에서 새 파일 하나만 `origin main` 에 올린 뒤 지운다.
- 전체 목록과 지난주 스냅샷은 `data_dir()/weekly/` 에만 둔다(볼트 안에는 한 화면짜리 요약 장만).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote
from xml.sax.saxutils import escape as xml_escape

SKILL_DIR = Path(__file__).resolve().parent
SKILLS_DIR = SKILL_DIR.parent
sys.path.insert(0, str(next(p / "_shared" for p in SKILL_DIR.parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir, env_values, load_env  # noqa: E402

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover
    yaml = None

EXCLUDED_DIRS = {".git", ".obsidian", ".trash", "node_modules"}
LINK_SKIP_DIRS = {"template", "reports"}
LINK_SKIP_PREFIXES = ("daily/주간/",)
LINK_SKIP_FILES = {"깨진링크 현황판.md"}
ACTIVE_ROOTS = ("10_NOTE", "20_THINKING", "30_SYSTEM")
SOURCE_CONNECT_PREFIXES = ("knowledge/concepts/", "knowledge/connections/", "knowledge/qa/")
INBOX_STALE_DAYS = 14
OLD_NOTE_MIN_AGE_DAYS = 14
OLD_NOTE_COOLDOWN_DAYS = 90
MAX_PUSH_ATTEMPTS = 3
TASK_NAME = r"my-skills\볼트 주간 점검"
SCHEDULE_TIME = "21:40"
MAX_AUDIT_SHOW = 3
MAX_REPEATED = 3
MAX_PROMOTIONS = 2
MAX_RESURFACED = 3
MAX_DAILY_CHARS = 3500
MAX_TOTAL_DAILY_CHARS = 18000
MAX_CANDIDATES = 20

WIKILINK_RE = re.compile(r"!?\[\[([^\[\]\r\n]+)\]\]")
MDLINK_RE = re.compile(r"!?\[[^\]\r\n]*\]\(([^()\r\n]+)\)")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
WEEK_RE = re.compile(r"^(\d{4})-W(\d{2})$")
RULE_VER_RE = re.compile(r"PKM_운용지침_v(\d+)|운용지침\s*v(\d+)")
WORD_RE = re.compile(r"[가-힣A-Za-z0-9]{2,}")

STOPWORDS = {
    "있다", "없다", "하다", "되다", "이다", "것이다", "수업", "생각", "정리", "내용",
    "관련", "대한", "위해", "통해", "그리고", "하지만", "그런데", "때문에", "경우",
    "노트", "기록", "메모", "오늘", "이번", "다음", "한다", "된다", "있는", "없는",
    "하는", "되는", "같은", "다른", "많은", "모든", "에서", "으로", "까지", "부터",
    "이다", "아니다", "이렇게", "그렇게", "어떤", "이런", "그런", "무엇", "어떻게",
    "this", "that", "with", "from", "have", "will", "into", "about", "what", "when",
}

SECRET_PATTERNS = [
    re.compile(r"\b(?:github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_\-]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_\-]{30,})"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b"),
    re.compile(r"(?i)((?:키|key|토큰|token|secret|시크릿|비밀번호|비번|암호|password|passwd|pw)\s*[:=：]\s*)(\S{6,})"),
    re.compile(r"\b(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{32,}\b"),
]

WEEKLY_PROMPT = """너는 초등 교사의 옵시디언 볼트 주간 돌아보기를 돕는 정리자다.
아래 자료 파일 @{file} 에는 이번 주({week_id}, {start_date} ~ {end_date})의 하루 기록(daily)과 다시 꺼내 볼 옛 메모 후보 목록이 들어 있다.

지킬 것:
- 글에 없는 내용을 지어내지 마라. 선생님이 직접 하신 말처럼 따옴표로 꾸며 쓰지 마라.
- "안 하셨습니다", "밀렸습니다", "부족합니다" 같은 다그치는 말을 쓰지 마라.
- 오래된 메모를 "낡았다" 또는 "쓸모없다"고 쓰지 마라.
- 설명·코드 상자 없이 아래 JSON 객체 하나만 출력하라.

{
  "repeated": [
    {"text": "이번 주 daily 에서 되풀이된 흐름 한 줄 (간결하게)", "dates": ["YYYY-MM-DD"]}
  ],
  "promotions": [
    {"text": "별도 노트로 올려 볼 만한 생각 한 줄", "dates": ["YYYY-MM-DD"]}
  ],
  "resurfaced": [
    {"note": "후보 목록의 정확한 노트 이름", "question": "선생님께 던지는 물음 하나"}
  ]
}

규칙:
- repeated: 2~3줄. 줄마다 근거 날짜(dates)를 1개 이상 넣되, 자료에 실제로 있는 이번 주 날짜만 쓴다. 일기가 0~1개면 억지로 반복을 만들지 말고 사실대로 짧게 적거나 빈 배열 [] 을 돌려준다.
- promotions: 0~2개. 정말 노트로 올릴 만한 것만 고른다. 없으면 빈 배열 [] 을 돌려준다. 줄마다 근거 날짜(dates)를 이번 주 실제 날짜로 넣는다.
- resurfaced: 0~3개. 반드시 '옛 메모 후보 목록'에 적힌 정확한 노트 이름만 쓴다. 이번 주 일과 이어지는 후보를 먼저 고르고, 없으면 오래 안 본 후보에서 고른다. 각 메모마다 물음(question) 하나를 붙인다.
- 문장은 담백하고 쉬운 한국어 존댓말(또는 짧은 메모체)로, 한 화면 안에 읽히게 짧게 쓴다.
"""

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ──────────────────────────── 기본 도우미 ────────────────────────────

def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def scrub_secrets(text: str) -> tuple[str, int]:
    """비밀값 모양을 `[비밀값 가림]` 으로 바꾼다(collect.py 참고)."""
    n = 0
    for pat in SECRET_PATTERNS:
        def rep(m: re.Match[str]) -> str:
            nonlocal n
            n += 1
            return (m.group(1) if m.re.groups else "") + "[비밀값 가림]"
        text = pat.sub(rep, text)
    return text, n


def weekly_data_dir(base: Path | None = None) -> Path:
    return (base or data_dir()) / "weekly"


def target_week_for_date(d: date) -> tuple[int, int]:
    """실행 날짜 기준 점검 대상 ISO 주.
    일요일(7)이면 그 주, 월~토(1~6)면 PC가 꺼져 늦게 돈 것으로 보고 방금 끝난 직전 주를 고른다.
    """
    end = d if d.isoweekday() == 7 else d - timedelta(days=d.isoweekday())
    iso = end.isocalendar()
    return iso.year, iso.week


def parse_week_id(week_id: str) -> tuple[int, int]:
    m = WEEK_RE.match(week_id.strip())
    if not m:
        raise ValueError(f"주 형식이 올바르지 않습니다(YYYY-Www): {week_id}")
    year, week = int(m.group(1)), int(m.group(2))
    # 유효한 ISO 주인지 확인
    date.fromisocalendar(year, week, 1)
    return year, week


def format_week_id(year: int, week: int) -> str:
    return f"{year:04d}-W{week:02d}"


def week_dates(year: int, week: int) -> list[date]:
    monday = date.fromisocalendar(year, week, 1)
    return [monday + timedelta(days=i) for i in range(7)]


def _run_quiet(cmd: list[str], cwd: Path | None = None, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )


def obsidian_open_vault() -> Path | None:
    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return None
    cfg_path = Path(appdata) / "obsidian" / "obsidian.json"
    try:
        vaults = json.loads(cfg_path.read_text(encoding="utf-8"))["vaults"]
    except (OSError, KeyError, ValueError):
        return None
    items = sorted(vaults.values(), key=lambda x: (not x.get("open"), -int(x.get("ts") or 0)))
    for item in items:
        p = Path(item.get("path", ""))
        if p.is_dir() and (p / "PKM_Rules").is_dir():
            return p
    return None


def resolve_vault_path(explicit: Path | None = None) -> Path:
    if explicit is not None:
        return explicit.expanduser().resolve()
    raw = (
        os.environ.get("PERSONAL_OBSIDANSYSTEM_MAIN__VAULT")
        or env_values("personal-obsidansystem-main").get("VAULT", "")
    ).strip()
    if raw:
        p = Path(raw).expanduser()
        if p.is_dir():
            return p.resolve()
    found = obsidian_open_vault()
    if found is not None:
        return found.resolve()
    raise SystemExit("볼트 경로를 찾지 못했습니다. --vault 또는 중앙 .env 의 PERSONAL_OBSIDANSYSTEM_MAIN__VAULT 를 확인하세요.")


def original_repo_root() -> Path:
    """worktree 안에서 돌려도 원래 my-skills 폴더 경로를 돌려준다."""
    try:
        res = _run_quiet(["git", "-C", str(SKILL_DIR), "rev-parse", "--git-common-dir"], timeout=10)
        if res.returncode == 0 and res.stdout.strip():
            common = Path(res.stdout.strip())
            if not common.is_absolute():
                common = (SKILL_DIR / common).resolve()
            if common.name == ".git":
                return common.parent
    except (OSError, subprocess.SubprocessError):
        pass
    return SKILL_DIR.parents[1]


def log_line(msg: str, log_path: Path | None = None, quiet: bool = False) -> None:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{stamp}] {msg}"
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    if not quiet:
        print(line)


# ──────────────────────────── 마크다운·프론트매터·링크 파싱 ────────────────────────────

def read_text_utf8(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def split_frontmatter(text: str) -> tuple[str, str]:
    m = re.match(r"^\ufeff?---\r?\n(.*?)\r?\n---(?:\r?\n|$)", text, re.S)
    if m:
        return m.group(1), text[m.end():]
    return "", text


def parse_frontmatter(fm_text: str) -> dict[str, Any]:
    if not fm_text.strip() or yaml is None:
        return {}
    try:
        loaded = yaml.safe_load(fm_text)
        return loaded if isinstance(loaded, dict) else {}
    except Exception:
        return {}


def is_sensitive(fm: dict[str, Any]) -> bool:
    val = fm.get("민감")
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.strip().lower() in ("true", "yes", "1", "참", "예")
    return False


def get_aliases(fm: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for k in ("aliases", "alias"):
        val = fm.get(k)
        if isinstance(val, list):
            out.extend(nfc(str(x).strip()) for x in val if str(x).strip())
        elif isinstance(val, str) and val.strip():
            out.append(nfc(val.strip()))
    return out


def strip_code_and_comments(text: str) -> str:
    """펜스드 코드 블록(```·~~~), 인라인 코드(`...`), 옵시디언 주석(%%...%%)을 줄 단위로 제거한다."""
    out: list[str] = []
    fence: tuple[str, int] | None = None
    in_comment = False
    for line in text.splitlines():
        if fence is not None:
            m = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= fence[1] and not m.group(2).strip():
                fence = None
            out.append("")
            continue
        m = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
        if m:
            ch, length = m.group(1)[0], len(m.group(1))
            if ch == "~" or "`" not in m.group(2):
                fence = (ch, length)
                out.append("")
                continue
        # 같은 줄의 %%...%% 제거 후 여러 줄 주석 상태 처리
        cleaned = re.sub(r"%%[^%]*%%", "", line)
        if in_comment:
            end_idx = cleaned.find("%%")
            if end_idx == -1:
                out.append("")
                continue
            cleaned = cleaned[end_idx + 2:]
            in_comment = False
        start_idx = cleaned.find("%%")
        if start_idx != -1:
            cleaned = cleaned[:start_idx]
            in_comment = True
        # 인라인 코드 스팬 제거
        cleaned = re.sub(r"(`+)[^`]*?\1", "", cleaned)
        out.append(cleaned)
    return "\n".join(out)


def extract_wikilinks(text: str) -> list[str]:
    """마크다운 본문/프론트매터에서 옵시디언 위키링크 대상만 뽑는다.
    표 안의 `\\|`, `#제목`, `|보이는 말`, NFC 정규화를 처리한다.
    `[[#제목]]` 처럼 자기 자신 안의 제목만 가리키는 링크는 깨진 링크가 아니다.
    """
    targets: list[str] = []
    for line in text.splitlines():
        is_table = line.lstrip().startswith("|")
        for m in WIKILINK_RE.finditer(line):
            raw = m.group(1)
            if is_table or r"\|" in raw:
                raw = raw.replace(r"\|", "|")
            target = nfc(raw.split("|", 1)[0].split("#", 1)[0].strip())
            if target:
                targets.append(target)
    return targets


def extract_md_links(text: str) -> list[str]:
    targets: list[str] = []
    for line in text.splitlines():
        for m in MDLINK_RE.finditer(line):
            u = m.group(1).strip()
            if not u or u.startswith("#") or re.match(r"^(https?|mailto|obsidian|file|data):", u, re.I):
                continue
            u = unquote(u.split("#", 1)[0]).strip()
            if u.startswith("<") and u.endswith(">"):
                u = u[1:-1].strip()
            u = nfc(u)
            if u:
                targets.append(u)
    return targets


# ──────────────────────────── 볼트 색인 & 점검 ────────────────────────────

class VaultIndex:
    def __init__(self, vault: Path) -> None:
        self.vault = vault.resolve()
        self.md_paths: dict[str, Path] = {}
        self.md_fm: dict[str, dict[str, Any]] = {}
        self.md_body: dict[str, str] = {}
        self.md_raw: dict[str, str] = {}
        self.by_stem: dict[str, list[str]] = defaultdict(list)
        self.by_rel_noext: dict[str, str] = {}
        self.by_alias: dict[str, list[str]] = defaultdict(list)
        self.all_files_by_rel: dict[str, str] = {}
        self.all_files_by_name: dict[str, list[str]] = defaultdict(list)
        self.incoming: dict[str, set[str]] = defaultdict(set)
        self.outgoing: dict[str, set[str]] = defaultdict(set)
        self.broken_links: list[dict[str, str]] = []
        self._build()

    def _build(self) -> None:
        for p in sorted(self.vault.rglob("*")):
            if not p.is_file():
                continue
            rel_parts = p.relative_to(self.vault).parts
            if any(part in EXCLUDED_DIRS for part in rel_parts):
                continue
            rel = nfc(p.relative_to(self.vault).as_posix())
            rel_l = rel.lower()
            self.all_files_by_rel[rel_l] = rel
            self.all_files_by_name[nfc(p.name).lower()].append(rel)
            if p.suffix.lower() != ".md":
                continue
            self.md_paths[rel] = p
            stem = nfc(p.stem).lower()
            self.by_stem[stem].append(rel)
            self.by_rel_noext[rel[:-3].lower()] = rel
            raw = read_text_utf8(p)
            fm_text, body = split_frontmatter(raw)
            fm = parse_frontmatter(fm_text)
            self.md_raw[rel] = raw
            self.md_fm[rel] = fm
            self.md_body[rel] = body
            for alias in get_aliases(fm):
                self.by_alias[alias.lower()].append(rel)

        for rel in self.md_paths:
            top = rel.split("/", 1)[0]
            if top in LINK_SKIP_DIRS or rel.startswith(LINK_SKIP_PREFIXES):
                continue
            fm_text, body = split_frontmatter(self.md_raw[rel])
            cleaned_body = strip_code_and_comments(body)
            wiki_targets = extract_wikilinks(fm_text) + extract_wikilinks(cleaned_body)
            for t in wiki_targets:
                resolved = self.resolve_link(t, rel)
                if resolved is None:
                    if rel not in LINK_SKIP_FILES:
                        self.broken_links.append({"source": rel, "target": t})
                elif resolved != rel:
                    self.incoming[resolved].add(rel)
                    self.outgoing[rel].add(resolved)
            for u in extract_md_links(cleaned_body):
                resolved = self.resolve_link(u, rel)
                if resolved is not None and resolved != rel:
                    self.incoming[resolved].add(rel)
                    self.outgoing[rel].add(resolved)

    def resolve_link(self, target: str, src_rel: str = "") -> str | None:
        t = nfc(target.replace("\\", "/").strip())
        if not t:
            return None
        if t.startswith("./"):
            t = t[2:]
        t_l = t.lower()
        t_noext = t_l[:-3] if t_l.endswith(".md") else t_l
        if t_noext in self.by_rel_noext:
            return self.by_rel_noext[t_noext]
        if t_l in self.all_files_by_rel:
            return self.all_files_by_rel[t_l]
        if "/" not in t:
            if t_noext in self.by_stem:
                return self.by_stem[t_noext][0]
            if t_l in self.all_files_by_name:
                return self.all_files_by_name[t_l][0]
            if t_noext in self.by_alias:
                return self.by_alias[t_noext][0]
        else:
            for k, val in self.by_rel_noext.items():
                if k.endswith("/" + t_noext):
                    return val
            for k, val in self.all_files_by_rel.items():
                if k.endswith("/" + t_l):
                    return val
        if src_rel and "/" in src_rel:
            src_dir = src_rel.rsplit("/", 1)[0]
            joined = nfc(f"{src_dir}/{t}").replace("\\", "/")
            # '../' 정규화
            parts: list[str] = []
            for part in joined.split("/"):
                if part in ("", "."):
                    continue
                if part == "..":
                    if parts:
                        parts.pop()
                else:
                    parts.append(part)
            cand_l = "/".join(parts).lower()
            cand_noext = cand_l[:-3] if cand_l.endswith(".md") else cand_l
            if cand_noext in self.by_rel_noext:
                return self.by_rel_noext[cand_noext]
            if cand_l in self.all_files_by_rel:
                return self.all_files_by_rel[cand_l]
        return None

    def active_notes(self) -> list[str]:
        return sorted(r for r in self.md_paths if r.split("/", 1)[0] in ACTIVE_ROOTS)

    def note_display_name(self, rel: str) -> str:
        return Path(rel).stem


def git_first_added_dates(vault: Path, folders: tuple[str, ...]) -> dict[str, date]:
    """폴더 안 파일이 git 에 처음 추가된 날짜를 한 번의 git log 로 읽는다."""
    out: dict[str, date] = {}
    if not (vault / ".git").exists() or not folders:
        return out
    try:
        res = _run_quiet(
            ["git", "-c", "core.quotepath=false", "-C", str(vault),
             "log", "--diff-filter=A", "--name-only", "--format=DATE:%aI", "--", *folders],
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return out
    if res.returncode != 0:
        return out
    cur_date: date | None = None
    for line in res.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("DATE:"):
            try:
                cur_date = datetime.fromisoformat(line[5:]).date()
            except ValueError:
                cur_date = None
        elif cur_date is not None:
            rel = nfc(line.replace("\\", "/"))
            if rel not in out or cur_date < out[rel]:
                out[rel] = cur_date
    return out


def parse_note_date(fm: dict[str, Any]) -> date | None:
    for key in ("created", "date", "작성일", "날짜"):
        val = fm.get(key)
        if isinstance(val, date) and not isinstance(val, datetime):
            return val
        if isinstance(val, datetime):
            return val.date()
        if isinstance(val, str):
            m = re.search(r"(\d{4}-\d{2}-\d{2})", val)
            if m:
                try:
                    return date.fromisoformat(m.group(1))
                except ValueError:
                    continue
    return None


def find_old_rule_refs(idx: VaultIndex) -> list[dict[str, Any]]:
    pkm_dir_prefix = "PKM_Rules/"
    versions: list[int] = []
    for rel in idx.md_paths:
        if rel.startswith(pkm_dir_prefix):
            m = re.match(r"^PKM_Rules/PKM_운용지침_v(\d+)\.md$", rel)
            if m:
                versions.append(int(m.group(1)))
    if not versions:
        return []
    latest_ver = max(versions)
    check_targets = sorted(
        rel for rel in idx.md_paths
        if rel in ("CLAUDE.md", "WORKER_START.md")
        or (rel.startswith(pkm_dir_prefix) and not re.match(r"^PKM_Rules/PKM_운용지침_v\d+\.md$", rel))
    )
    findings: list[dict[str, Any]] = []
    for rel in check_targets:
        found_vers: set[int] = set()
        count = 0
        for line in idx.md_raw[rel].splitlines():
            for m in RULE_VER_RE.finditer(line):
                v = int(m.group(1) or m.group(2))
                if v < latest_ver:
                    found_vers.add(v)
                    count += 1
        if found_vers:
            old_labels = ", ".join(f"v{v}" for v in sorted(found_vers))
            findings.append({
                "key": rel,
                "label": f"`{rel}` ({old_labels}, {count}곳)",
                "versions": sorted(found_vers),
                "count": count,
            })
    return findings


def run_audit(idx: VaultIndex, today: date, git_dates: dict[str, date] | None = None) -> dict[str, Any]:
    active = idx.active_notes()
    orphans = [r for r in active if not idx.incoming[r]]

    broken_by_target: dict[str, list[str]] = defaultdict(list)
    for b in idx.broken_links:
        broken_by_target[b["target"]].append(b["source"])
    broken_items = [
        {"key": t.lower(), "target": t, "sources": sorted(set(srcs)), "count": len(srcs)}
        for t, srcs in sorted(broken_by_target.items(), key=lambda x: x[0].lower())
    ]

    # Clippings 중 knowledge/sources/ 에서 참조되지 않은 파일
    source_texts = nfc("\n".join(idx.md_raw[r] for r in idx.md_paths if r.startswith("knowledge/sources/"))).lower()
    un_ingested = [
        c for c in sorted(r for r in idx.md_paths if r.startswith("Clippings/"))
        if nfc(Path(c).stem).lower() not in source_texts and nfc(Path(c).name).lower() not in source_texts
    ]

    # knowledge/sources/ 중 개념(concepts/connections/qa)이나 정본 노트(ACTIVE_ROOTS)에서 가리키지 않는 문서
    # (PKM_Rules/AGENTS.md Lint: '개념에 연결되지 않은 source 문서' — index/log·동료 source·바깥쪽 링크는 연결로 치지 않음)
    disconnected_sources = [
        s for s in sorted(r for r in idx.md_paths if r.startswith("knowledge/sources/"))
        if not any(
            inc.startswith(SOURCE_CONNECT_PREFIXES) or inc.split("/", 1)[0] in ACTIVE_ROOTS
            for inc in idx.incoming[s]
        )
    ]

    old_rule_refs = find_old_rule_refs(idx)

    # 00_Inbox 에 14일 초과 머문 노트
    dates_map = git_dates if git_dates is not None else git_first_added_dates(idx.vault, ("00_Inbox",))
    stale_inbox = []
    for rel in sorted(r for r in idx.md_paths if r.startswith("00_Inbox/")):
        added = parse_note_date(idx.md_fm[rel]) or dates_map.get(rel) or date.fromtimestamp(idx.md_paths[rel].stat().st_mtime)
        age_days = (today - added).days
        if age_days > INBOX_STALE_DAYS:
            stale_inbox.append({"key": rel, "path": rel, "since": added.isoformat(), "days": age_days})

    return {
        "counts": {
            "active": len(active),
            "orphans": len(orphans),
            "broken_targets": len(broken_items),
            "broken_occurrences": len(idx.broken_links),
            "un_ingested_clippings": len(un_ingested),
            "disconnected_sources": len(disconnected_sources),
            "old_rule_refs": len(old_rule_refs),
            "stale_inbox": len(stale_inbox),
        },
        "broken_links": broken_items,
        "orphans": orphans,
        "un_ingested_clippings": un_ingested,
        "disconnected_sources": disconnected_sources,
        "old_rule_refs": old_rule_refs,
        "stale_inbox": stale_inbox,
    }


def diff_audits(current: dict[str, Any], previous: dict[str, Any] | None) -> dict[str, Any]:
    if previous is None:
        return {"first_week": True, "new": {}, "resolved": {}}
    cats = ("broken_links", "orphans", "un_ingested_clippings", "disconnected_sources", "old_rule_refs", "stale_inbox")
    dict_cats = {"broken_links", "old_rule_refs", "stale_inbox"}
    new_map: dict[str, list[Any]] = {}
    resolved_map: dict[str, list[str]] = {}
    for cat in cats:
        cur_keys = {x["key"] for x in current[cat]} if cat in dict_cats else set(current[cat])
        prev_keys = {x["key"] for x in previous[cat]} if cat in dict_cats else set(previous[cat])
        added = cur_keys - prev_keys
        new_map[cat] = [x for x in current[cat] if x["key"] in added] if cat in dict_cats else sorted(added)
        resolved_map[cat] = sorted(prev_keys - cur_keys)
    return {"first_week": False, "new": new_map, "resolved": resolved_map}


# ──────────────────────────── 일기·옛 메모 후보 ────────────────────────────

def collect_week_dailies(idx: VaultIndex, dates: list[date]) -> tuple[list[dict[str, Any]], bool]:
    dailies: list[dict[str, Any]] = []
    any_sensitive = False
    for d in dates:
        ds = d.isoformat()
        rel = f"daily/{ds}.md"
        if rel not in idx.md_paths:
            continue
        fm = idx.md_fm[rel]
        sens = is_sensitive(fm)
        if sens:
            any_sensitive = True
        body_clean = strip_code_and_comments(idx.md_body[rel]).strip()
        scrubbed, _ = scrub_secrets(body_clean)
        dailies.append({
            "date": ds,
            "rel": rel,
            "sensitive": sens,
            "text": scrubbed,
            "links": {r for r in idx.outgoing[rel]},
        })
    return dailies, any_sensitive


def _extract_keywords(text: str) -> set[str]:
    words = set()
    for w in WORD_RE.findall(text.lower()):
        if w in STOPWORDS or w.isdigit() or len(w) < 2:
            continue
        words.add(w)
    return words


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"shown_old_notes": {}}
    try:
        st = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"shown_old_notes": {}}
    if not isinstance(st, dict):
        return {"shown_old_notes": {}}
    st.setdefault("shown_old_notes", {})
    return st


def save_state(st: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def in_cooldown(rel: str, shown_old_notes: dict[str, str], today: date) -> bool:
    raw = shown_old_notes.get(rel)
    if not raw:
        return False
    try:
        last_shown = date.fromisoformat(raw)
    except ValueError:
        return False
    return (today - last_shown).days < OLD_NOTE_COOLDOWN_DAYS


def select_old_note_candidates(
    idx: VaultIndex,
    dailies: list[dict[str, Any]],
    shown_old_notes: dict[str, str],
    today: date,
    git_dates: dict[str, date] | None = None,
) -> list[dict[str, Any]]:
    """민감 노트를 빼고, 90일 내 노출되지 않은 활성 노트 중 이번 주 일과 이어지는 것 → 오래 안 본 것 순으로 고른다."""
    daily_text = "\n".join(d["text"] for d in dailies)
    daily_keywords = _extract_keywords(daily_text)
    daily_links = set().union(*(d["links"] for d in dailies)) if dailies else set()
    dates_map = git_dates if git_dates is not None else git_first_added_dates(idx.vault, ACTIVE_ROOTS)

    scored: list[tuple[int, date, str, dict[str, Any]]] = []
    for rel in idx.active_notes():
        fm = idx.md_fm[rel]
        if is_sensitive(fm) or in_cooldown(rel, shown_old_notes, today):
            continue
        note_dt = parse_note_date(fm) or dates_map.get(rel) or date.fromtimestamp(idx.md_paths[rel].stat().st_mtime)
        if (today - note_dt).days < OLD_NOTE_MIN_AGE_DAYS:
            continue

        stem = Path(rel).stem
        topic_val = fm.get("topic")
        topic_text = " ".join(str(x) for x in topic_val) if isinstance(topic_val, list) else str(topic_val or "")
        body_clean = strip_code_and_comments(idx.md_body[rel]).strip()
        excerpt_raw = re.sub(r"\s+", " ", body_clean)[:280]
        excerpt, _ = scrub_secrets(excerpt_raw)

        note_words = _extract_keywords(f"{stem} {topic_text}")
        overlap = len(daily_keywords & note_words) if daily_keywords else 0
        if rel in daily_links:
            overlap += 5

        scored.append((overlap, note_dt, rel, {
            "rel": rel,
            "name": stem,
            "overlap": overlap,
            "date": note_dt.isoformat(),
            "excerpt": excerpt,
        }))

    connected = sorted([x for x in scored if x[0] > 0], key=lambda x: (-x[0], x[1], x[2]))
    oldest = sorted([x for x in scored if x[0] == 0], key=lambda x: (x[1], x[2]))

    picked: list[dict[str, Any]] = []
    for _score, _dt, _rel, item in connected[:12]:
        picked.append(item)
    remain = MAX_CANDIDATES - len(picked)
    for _score, _dt, _rel, item in oldest[:max(0, remain)]:
        picked.append(item)
    return picked


# ──────────────────────────── AI 호출 및 검증 ────────────────────────────

def build_gemini_input(
    week_id: str,
    dates: list[date],
    dailies: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
) -> str:
    lines = [
        f"# 주간 점검 자료 {week_id} ({dates[0].isoformat()} ~ {dates[-1].isoformat()})",
        "",
        "## 이번 주 일기 (daily)",
    ]
    if not dailies:
        lines.append("(이번 주 일기 파일이 없습니다.)")
    else:
        total = 0
        for d in dailies:
            text = d["text"]
            if len(text) > MAX_DAILY_CHARS:
                text = text[:MAX_DAILY_CHARS] + "\n...(이하 줄임)"
            if total + len(text) > MAX_TOTAL_DAILY_CHARS:
                remain = max(0, MAX_TOTAL_DAILY_CHARS - total)
                if remain < 200:
                    lines.append(f"\n### {d['date']}\n(분량 제한으로 줄임)")
                    continue
                text = text[:remain] + "\n...(이하 줄임)"
            total += len(text)
            lines.append(f"\n### {d['date']}")
            lines.append(text)
    lines.extend(["", "## 옛 메모 후보 목록"])
    if not candidates:
        lines.append("(후보 없음)")
    else:
        for c in candidates:
            tag = "이어짐" if c["overlap"] > 0 else "옛 메모"
            lines.append(f"- 노트: {c['name']} | 분류: {tag} | 날짜: {c['date']} | 요약: {c['excerpt']}")
    return "\n".join(lines) + "\n"


def default_gemini_ask(file: Path, prompt: str, work: Path) -> str:
    sys.path.insert(0, str(SKILLS_DIR / "util-notebooklm"))
    from nlm import gemini_ask  # noqa: E402
    answer, _model = gemini_ask(file, prompt, work=work, model_timeout=60)
    return answer


def extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    m = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, re.S)
    if m:
        text = m.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("JSON 객체를 찾지 못함")
    data = json.loads(text[start:end + 1])
    if not isinstance(data, dict):
        raise ValueError("JSON 최상위가 객체가 아님")
    return data


def _inline_links_valid(text: str, idx: VaultIndex, valid_week_dates: set[str]) -> bool:
    for target in extract_wikilinks(text):
        if DATE_RE.match(target):
            if target not in valid_week_dates:
                return False
            continue
        if idx.resolve_link(target) is None:
            return False
    return True


def verify_ai_output(
    raw_obj: dict[str, Any],
    idx: VaultIndex,
    week_daily_dates: set[str],
    candidates: list[dict[str, Any]],
    shown_old_notes: dict[str, str],
    today: date,
) -> dict[str, Any]:
    """AI 가 돌려준 근거 링크와 노트 이름을 프로그램이 직접 검증한다."""
    cand_by_name: dict[str, dict[str, Any]] = {nfc(c["name"]).lower(): c for c in candidates}
    dropped = 0

    def clean_dated_list(items: Any, limit: int) -> list[dict[str, Any]]:
        nonlocal dropped
        out: list[dict[str, Any]] = []
        if not isinstance(items, list):
            return out
        for item in items:
            if not isinstance(item, dict):
                dropped += 1
                continue
            text = nfc(str(item.get("text") or "").strip())
            if not text:
                dropped += 1
                continue
            raw_dates = item.get("dates") or []
            if isinstance(raw_dates, str):
                raw_dates = [raw_dates]
            valid_dates = []
            has_bad_date = False
            for d in raw_dates:
                ds = str(d).strip().strip("[]").split("|", 1)[0].strip()
                if ds in week_daily_dates:
                    if ds not in valid_dates:
                        valid_dates.append(ds)
                elif ds:
                    has_bad_date = True
            if has_bad_date or not valid_dates:
                dropped += 1
                continue
            if not _inline_links_valid(text, idx, week_daily_dates):
                dropped += 1
                continue
            out.append({"text": text, "dates": valid_dates})
            if len(out) >= limit:
                break
        return out

    repeated = clean_dated_list(raw_obj.get("repeated"), MAX_REPEATED)
    promotions = clean_dated_list(raw_obj.get("promotions"), MAX_PROMOTIONS)

    resurfaced: list[dict[str, Any]] = []
    seen_rels: set[str] = set()
    raw_res = raw_obj.get("resurfaced") or []
    if isinstance(raw_res, list):
        for item in raw_res:
            if not isinstance(item, dict):
                dropped += 1
                continue
            note_name = nfc(str(item.get("note") or "").strip())
            note_name = note_name.strip("[]")
            note_name = note_name.split("|", 1)[0].split("#", 1)[0].strip()
            question = nfc(str(item.get("question") or "").strip())
            if not note_name or not question:
                dropped += 1
                continue
            cand = cand_by_name.get(note_name.lower())
            if cand is None:
                # 파일명 전체나 경로로 온 경우도 후보 안에서만 확인
                resolved = idx.resolve_link(note_name)
                cand = next((c for c in candidates if c["rel"] == resolved), None)
            if cand is None:
                dropped += 1
                continue
            rel = cand["rel"]
            if rel in seen_rels:
                continue
            if is_sensitive(idx.md_fm.get(rel, {})) or in_cooldown(rel, shown_old_notes, today):
                dropped += 1
                continue
            if not _inline_links_valid(question, idx, week_daily_dates):
                dropped += 1
                continue
            seen_rels.add(rel)
            resurfaced.append({"rel": rel, "name": cand["name"], "question": question})
            if len(resurfaced) >= MAX_RESURFACED:
                break

    return {
        "repeated": repeated,
        "promotions": promotions,
        "resurfaced": resurfaced,
        "dropped": dropped,
    }


# ──────────────────────────── 한 장 만들기 ────────────────────────────

def _inline_code(text: str) -> str:
    """대상 문자열에 백틱이 있어도 인라인 코드 밖으로 새어 나오지 않게 감싼다."""
    longest = max((len(m.group(0)) for m in re.finditer(r"`+", text)), default=0)
    fence = "`" * (longest + 1)
    pad = " " if (text.startswith("`") or text.endswith("`")) else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def _counts_summary_line(counts: dict[str, int]) -> str:
    return (
        f"활성 {counts['active']} · 깨진 링크 {counts['broken_targets']} · 외톨이 {counts['orphans']}"
        f" · Clippings 미반영 {counts['un_ingested_clippings']} · 미연결 source {counts['disconnected_sources']}"
        f" · 옛 판 번호 {counts['old_rule_refs']} · 00_Inbox 2주 초과 {counts['stale_inbox']}"
    )


def _format_audit_lines(audit: dict[str, Any], diff: dict[str, Any]) -> list[str]:
    counts = audit["counts"]
    lines: list[str] = []

    if diff["first_week"]:
        lines.append(f"첫 점검(기준 기록): {_counts_summary_line(counts)}")
        src_data = {k: audit[k] for k in (
            "broken_links", "orphans", "un_ingested_clippings",
            "disconnected_sources", "old_rule_refs", "stale_inbox",
        )}
        cat_labels = [
            ("broken_links", "깨진 링크"),
            ("orphans", "외톨이 노트"),
            ("un_ingested_clippings", "위키 미반영 Clippings"),
            ("disconnected_sources", "어디에도 안 이어진 knowledge/sources"),
            ("old_rule_refs", "규칙 문서의 옛 판 번호"),
            ("stale_inbox", "00_Inbox 2주 초과"),
        ]
    else:
        src_data = diff["new"]
        total_new = sum(len(v) for v in src_data.values())
        resolved_total = sum(len(v) for v in diff["resolved"].values())
        if total_new == 0:
            line = f"지난주와 같음(외톨이 {counts['orphans']}개)"
            if resolved_total > 0:
                line += f" · 해결 {resolved_total}개"
            return [line]
        cat_labels = [
            ("broken_links", "새로 깨진 링크"),
            ("orphans", "새로 외톨이 노트"),
            ("un_ingested_clippings", "새로 위키 미반영 Clippings"),
            ("disconnected_sources", "새로 미연결 knowledge/sources"),
            ("old_rule_refs", "새로 생긴 옛 판 번호 참조"),
            ("stale_inbox", "새로 2주 넘은 00_Inbox"),
        ]

    num = 1
    for cat, title in cat_labels:
        items = src_data.get(cat) or []
        if not items:
            continue
        shown = items[:MAX_AUDIT_SHOW]
        rest = len(items) - len(shown)
        parts = []
        for it in shown:
            if cat == "broken_links":
                src_note = Path(it["sources"][0]).stem
                target_link = f"[[{it['target']}]]"
                parts.append(f"{_inline_code(target_link)}({it['count']}곳, 예: [[{src_note}]])")
            elif cat == "old_rule_refs":
                parts.append(it["label"])
            elif cat == "stale_inbox":
                parts.append(f"[[{Path(it['path']).stem}]]({it['days']}일)")
            else:
                parts.append(f"[[{Path(it).stem}]]")
        tail = f" 외 {rest}개" if rest > 0 else ""
        lines.append(f"{num}. {title} {len(items)}개 — " + ", ".join(parts) + tail)
        num += 1

    if diff["first_week"]:
        lines.append("(전체 목록은 데이터 폴더)")
    else:
        resolved_total = sum(len(v) for v in diff["resolved"].values())
        extra = f" · 해결 {resolved_total}" if resolved_total > 0 else ""
        lines.append(f"나머지(전체): {_counts_summary_line(counts)}{extra} (전체 목록은 데이터 폴더)")
    return lines


def render_weekly_note(
    week_id: str,
    dates: list[date],
    dailies: list[dict[str, Any]],
    any_sensitive: bool,
    ai_result: dict[str, Any] | None,
    ai_error: str | None,
    audit: dict[str, Any],
    diff: dict[str, Any],
) -> str:
    period = f"{dates[0].isoformat()} ~ {dates[-1].isoformat()}"
    fm_lines = [
        "---",
        "type: 주간점검",
        f"week: {week_id}",
        f"기간: {period}",
    ]
    if any_sensitive:
        fm_lines.append("민감: true")
    fm_lines.extend(["---", f"# 주간 점검 {week_id} ({period})", ""])
    lines = fm_lines

    if ai_error:
        lines.append(f"> AI 정리를 건너뛰었습니다(점검만 기록): {ai_error}")
        lines.append("")

    # 1. 이번 주에 되풀이된 것
    lines.append("## 1. 이번 주에 되풀이된 것")
    if not dailies:
        lines.append("- 이번 주 daily 일기가 없습니다.")
    elif ai_result and ai_result["repeated"]:
        for item in ai_result["repeated"]:
            date_links = " ".join(f"[[{d}]]" for d in item["dates"])
            lines.append(f"- {item['text']} {date_links}")
    elif len(dailies) <= 2:
        date_links = " ".join(f"[[{d['date']}]]" for d in dailies)
        lines.append(f"- 이번 주 일기는 {len(dailies)}일치({date_links})뿐이라 되풀이된 흐름을 따로 뽑지 않았습니다.")
    else:
        date_links = " ".join(f"[[{d['date']}]]" for d in dailies)
        lines.append(f"- 이번 주 일기 {len(dailies)}일치({date_links})가 있습니다. AI 정리를 건너뛰어 요약은 비어 있습니다.")
    lines.append("")

    # 2. 노트로 올려 볼 만한 것 (없으면 칸 자체를 뺀다)
    if ai_result and ai_result["promotions"]:
        lines.append("## 2. 노트로 올려 볼 만한 것")
        for item in ai_result["promotions"]:
            date_links = " ".join(f"[[{d}]]" for d in item["dates"])
            lines.append(f"- {item['text']} {date_links}")
        lines.append("")

    # 3. 다시 꺼내 본 옛 메모
    lines.append("## 3. 다시 꺼내 본 옛 메모")
    if ai_result and ai_result["resurfaced"]:
        for item in ai_result["resurfaced"]:
            lines.append(f"- [[{item['name']}]] — {item['question']}")
    else:
        lines.append("- 이번 주에 새로 꺼낸 옛 메모가 없습니다.")
    lines.append("")

    # 4. 볼트 점검
    lines.append("## 4. 볼트 점검")
    lines.extend(_format_audit_lines(audit, diff))
    lines.append("")
    return "\n".join(lines)


# ──────────────────────────── git worktree 로 올리기 ────────────────────────────

def _commit_cmd(wt_dir: Path, commit_msg: str) -> list[str]:
    cfg: list[str] = []
    if not _run_quiet(["git", "-C", str(wt_dir), "config", "--get", "user.name"], timeout=10).stdout.strip():
        cfg.extend(["-c", "user.name=vault-weekly"])
    if not _run_quiet(["git", "-C", str(wt_dir), "config", "--get", "user.email"], timeout=10).stdout.strip():
        cfg.extend(["-c", "user.email=vault-weekly@local"])
    return ["git", *cfg, "-C", str(wt_dir), "commit", "-m", commit_msg]


def publish_to_vault(
    vault: Path,
    rel_path: str,
    content: str,
    commit_msg: str,
    *,
    max_attempts: int = MAX_PUSH_ATTEMPTS,
    retry_wait: float = 2.0,
) -> str:
    """볼트 작업 폴더를 건드리지 않고 임시 worktree 에서 새 파일 하나만 origin main 에 올린다.
    이미 파일이 있으면 덮지 않고 건너뛴다. push 가 겹쳐 거절되면 다시 받아 최대 max_attempts 회 시도한다.
    """
    if (vault / rel_path).exists():
        return "exists_local"

    fetch = _run_quiet(["git", "-C", str(vault), "fetch", "origin", "main"], timeout=60)
    if fetch.returncode != 0:
        raise RuntimeError(f"볼트 fetch 실패: {fetch.stderr.strip() or fetch.stdout.strip()}")
    if _run_quiet(["git", "-C", str(vault), "cat-file", "-e", f"origin/main:{rel_path}"], timeout=15).returncode == 0:
        return "exists_remote"

    wt_dir = Path(tempfile.mkdtemp(prefix="vault-weekly-"))
    try:
        add_wt = _run_quiet(["git", "-C", str(vault), "worktree", "add", "--detach", str(wt_dir), "origin/main"], timeout=60)
        if add_wt.returncode != 0:
            raise RuntimeError(f"worktree 생성 실패: {add_wt.stderr.strip() or add_wt.stdout.strip()}")

        last_err = ""
        for attempt in range(1, max(1, max_attempts) + 1):
            if attempt > 1:
                if retry_wait > 0:
                    time.sleep(retry_wait)
                refetch = _run_quiet(["git", "-C", str(vault), "fetch", "origin", "main"], timeout=60)
                if refetch.returncode != 0:
                    last_err = refetch.stderr.strip() or refetch.stdout.strip()
                    continue
                if _run_quiet(["git", "-C", str(vault), "cat-file", "-e", f"origin/main:{rel_path}"], timeout=15).returncode == 0:
                    return "exists_remote"
                reset = _run_quiet(["git", "-C", str(wt_dir), "reset", "--hard", "origin/main"], timeout=30)
                if reset.returncode != 0:
                    raise RuntimeError(f"worktree reset 실패: {reset.stderr.strip() or reset.stdout.strip()}")
                _run_quiet(["git", "-C", str(wt_dir), "clean", "-fd"], timeout=15)

            target = wt_dir / rel_path
            if target.exists():
                return "exists_remote"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

            for step, cmd in (
                ("git add", ["git", "-C", str(wt_dir), "add", "--", rel_path]),
                ("git commit", _commit_cmd(wt_dir, commit_msg)),
            ):
                res = _run_quiet(cmd, timeout=30)
                if res.returncode != 0:
                    raise RuntimeError(f"{step} 실패: {res.stderr.strip() or res.stdout.strip()}")

            st_push = _run_quiet(["git", "-C", str(wt_dir), "push", "origin", "HEAD:main"], timeout=60)
            if st_push.returncode == 0:
                return "pushed"
            last_err = st_push.stderr.strip() or st_push.stdout.strip()
        raise RuntimeError(f"git push 실패({max_attempts}회 시도): {last_err}")
    finally:
        _run_quiet(["git", "-C", str(vault), "worktree", "remove", "--force", str(wt_dir)], timeout=30)
        shutil.rmtree(wt_dir, ignore_errors=True)
        _run_quiet(["git", "-C", str(vault), "worktree", "prune"], timeout=15)


# ──────────────────────────── 지난 스냅샷 읽기 ────────────────────────────

def find_previous_snapshot(snap_dir: Path, week_id: str) -> dict[str, Any] | None:
    if not snap_dir.is_dir():
        return None
    candidates = sorted(p for p in snap_dir.glob("*.json") if p.stem < week_id)
    if not candidates:
        return None
    try:
        return json.loads(candidates[-1].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ──────────────────────────── 실행 본체 ────────────────────────────

def run_weekly(
    *,
    vault: Path,
    week: str | None = None,
    today: date | None = None,
    dry_run: bool = False,
    no_ai: bool = False,
    quiet: bool = False,
    data_base: Path | None = None,
    ask_fn: Callable[[Path, str, Path], str] | None = None,
    publish_fn: Callable[[Path, str, str, str], str] | None = None,
) -> dict[str, Any]:
    today = today or date.today()
    year, wk = parse_week_id(week) if week else target_week_for_date(today)
    week_id = format_week_id(year, wk)
    dates = week_dates(year, wk)
    rel_out = f"daily/주간/{week_id}.md"

    base = weekly_data_dir(data_base)
    snap_dir = base / "snapshots"
    report_dir = base / ("dry_run" if dry_run else "reports")
    full_dir = base / ("dry_run" if dry_run else "details")
    state_path = base / "state.json"
    log_path = base / "log.txt"

    log_line(f"주간 점검 시작: {week_id} ({'dry-run' if dry_run else '실행'})", log_path, quiet)

    # 이미 볼트에 파일이 있으면 덮지 않고 끝낸다(dry-run 은 확인만 로그)
    if not dry_run and (vault / rel_out).exists():
        log_line(f"이미 있어 건너뜀: {rel_out}", log_path, quiet)
        return {"status": "exists_local", "week_id": week_id, "rel_path": rel_out}

    idx = VaultIndex(vault)
    git_dates = git_first_added_dates(vault, (*ACTIVE_ROOTS, "00_Inbox"))
    audit = run_audit(idx, today, git_dates=git_dates)
    prev = find_previous_snapshot(snap_dir, week_id)
    diff = diff_audits(audit, prev)

    dailies, any_sensitive = collect_week_dailies(idx, dates)
    state = load_state(state_path)
    shown_old_notes: dict[str, str] = state["shown_old_notes"]
    candidates = select_old_note_candidates(idx, dailies, shown_old_notes, today, git_dates=git_dates)

    ai_result: dict[str, Any] | None = None
    ai_error: str | None = None
    if no_ai:
        ai_error = "--no-ai 지정"
    elif not dailies and not candidates:
        ai_result = {"repeated": [], "promotions": [], "resurfaced": [], "dropped": 0}
    else:
        work_dir = base / "gemini_work"
        work_dir.mkdir(parents=True, exist_ok=True)
        input_path = work_dir / f"weekly-{week_id}.md"
        input_text = build_gemini_input(week_id, dates, dailies, candidates)
        input_path.write_text(input_text, encoding="utf-8")
        prompt = (
            WEEKLY_PROMPT
            .replace("{week_id}", week_id)
            .replace("{start_date}", dates[0].isoformat())
            .replace("{end_date}", dates[-1].isoformat())
        )
        try:
            caller = ask_fn or default_gemini_ask
            raw_answer = caller(input_path, prompt, work_dir)
            parsed = extract_json_object(raw_answer)
            ai_result = verify_ai_output(
                parsed,
                idx,
                {d["date"] for d in dailies},
                candidates,
                shown_old_notes,
                today,
            )
            if ai_result["dropped"]:
                log_line(f"근거 확인에서 {ai_result['dropped']}줄 제외", log_path, quiet)
        except Exception as exc:  # noqa: BLE001
            ai_error = str(exc).splitlines()[0][:120]
            log_line(f"AI 실패(점검만으로 진행): {ai_error}", log_path, quiet)

    note_md = render_weekly_note(week_id, dates, dailies, any_sensitive, ai_result, ai_error, audit, diff)

    report_dir.mkdir(parents=True, exist_ok=True)
    full_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"{week_id}.md"
    full_path = full_dir / f"{week_id}-full.json"
    report_path.write_text(note_md, encoding="utf-8")
    full_payload = {
        "week_id": week_id,
        "period": [dates[0].isoformat(), dates[-1].isoformat()],
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "dry_run": dry_run,
        "sensitive": any_sensitive,
        "audit": audit,
        "diff": diff,
        "ai_error": ai_error,
        "ai_dropped": ai_result["dropped"] if ai_result else 0,
    }
    full_path.write_text(json.dumps(full_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    status = "dry_run"
    if not dry_run:
        pub = publish_fn or publish_to_vault
        status = pub(vault, rel_out, note_md, f"weekly: {week_id} 주간 점검")
        if status == "pushed":
            snap_dir.mkdir(parents=True, exist_ok=True)
            (snap_dir / f"{week_id}.json").write_text(
                json.dumps({"week_id": week_id, **audit}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            if ai_result:
                for item in ai_result["resurfaced"]:
                    shown_old_notes[item["rel"]] = today.isoformat()
            save_state(state, state_path)

    log_line(f"주간 점검 끝: {week_id} status={status} report={report_path}", log_path, quiet)
    return {
        "status": status,
        "week_id": week_id,
        "rel_path": rel_out,
        "report_path": report_path,
        "full_path": full_path,
        "sensitive": any_sensitive,
        "audit": audit,
        "diff": diff,
        "ai_error": ai_error,
        "ai_result": ai_result,
    }


# ──────────────────────────── 예약 명령 만들기 ────────────────────────────

def build_schedule_xml(pythonw: Path, script_path: Path, run_time: str = SCHEDULE_TIME) -> str:
    start_dt = f"{date.today().isoformat()}T{run_time}:00"
    py_str = xml_escape(str(pythonw))
    args_str = xml_escape(f'"{script_path}" run --quiet')
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>매주 일요일 밤 옵시디언 볼트 주간 점검 한 장을 만듭니다.</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{start_dt}</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByWeek>
        <DaysOfWeek>
          <Sunday />
        </DaysOfWeek>
        <WeeksInterval>1</WeeksInterval>
      </ScheduleByWeek>
    </CalendarTrigger>
  </Triggers>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>true</Hidden>
    <ExecutionTimeLimit>PT30M</ExecutionTimeLimit>
    <RestartOnFailure>
      <Interval>PT30M</Interval>
      <Count>3</Count>
    </RestartOnFailure>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{py_str}</Command>
      <Arguments>{args_str}</Arguments>
    </Exec>
  </Actions>
</Task>
"""


def schedule_task(print_only: bool = False) -> int:
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe") if exe.name.lower() == "python.exe" else exe
    repo = original_repo_root()
    script_path = repo / "skills" / "personal-obsidansystem-main" / "vault_weekly.py"
    xml_text = build_schedule_xml(pythonw, script_path, SCHEDULE_TIME)
    if print_only:
        print(f"작업 이름: {TASK_NAME}")
        print(f"명령: schtasks /Create /F /TN \"{TASK_NAME}\" /XML <임시.xml>")
        print(xml_text)
        return 0
    fd, tmp_name = tempfile.mkstemp(prefix="vault-weekly-task-", suffix=".xml")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        tmp_path.write_text(xml_text, encoding="utf-16")
        res = _run_quiet(["schtasks", "/Create", "/F", "/TN", TASK_NAME, "/XML", str(tmp_path)], timeout=30)
        if res.stdout.strip():
            print(res.stdout.strip())
        if res.stderr.strip():
            print(res.stderr.strip(), file=sys.stderr)
        return res.returncode
    finally:
        tmp_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        if s is not None and hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    load_env()
    ap = argparse.ArgumentParser(description="옵시디언 볼트 주간 점검")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="주간 점검 실행")
    p_run.add_argument("--week", default=None, help="대상 ISO 주(예: 2026-W53)")
    p_run.add_argument("--today", default=None, help="기준 날짜(YYYY-MM-DD, 시험용)")
    p_run.add_argument("--vault", type=Path, default=None, help="볼트 경로")
    p_run.add_argument("--dry-run", action="store_true", help="볼트·저장소를 건드리지 않고 데이터 폴더에만 저장")
    p_run.add_argument("--no-ai", action="store_true", help="AI 정리를 건너뛰고 볼트 점검만 수행")
    p_run.add_argument("--quiet", action="store_true", help="예약 실행용(표준 출력 없이 로그만)")

    p_sch = sub.add_parser("schedule", help="매주 일요일 21:40 Windows 작업 스케줄러 등록")
    p_sch.add_argument("--print", dest="print_only", action="store_true", help="등록하지 않고 XML·명령만 출력")

    args = ap.parse_args(argv)
    if args.cmd == "schedule":
        return schedule_task(print_only=args.print_only)

    today = date.fromisoformat(args.today) if args.today else date.today()
    try:
        vault = resolve_vault_path(args.vault)
        res = run_weekly(
            vault=vault,
            week=args.week,
            today=today,
            dry_run=args.dry_run,
            no_ai=args.no_ai,
            quiet=args.quiet,
        )
    except Exception as exc:  # noqa: BLE001
        log_line(f"주간 점검 실패: {exc}", weekly_data_dir() / "log.txt", quiet=True)
        if not args.quiet and sys.stderr is not None:
            print(f"실패: {exc}", file=sys.stderr)
        return 1
    if not args.quiet and res.get("report_path"):
        print(f"보고서: {res['report_path']}")
        print(f"전체 목록: {res['full_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
