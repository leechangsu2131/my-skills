"""가진 스킬·프로젝트 목록 (ISSUE-254 ①) — 화면 없이 자료만 읽는다.

- skills(): 저장소 `origin/main` 의 skills/*/SKILL.md 를 git 두 번(ls-tree·cat-file --batch)으로 읽어 줄로 만든다.
- projects(): 공유 설정의 project_ids·chat_history 로 계정의 프로젝트 줄을 만든다(같은 주소 번호는 한 줄).
- find()·usage()·reference(): 찾기, 스킬별 써 본 작업자, 일 맡길 때 앞에 붙일 말.
- pack()·export(): 스킬 하나를 git 에 든 파일만 zip 으로, 여러 개를 폴더에(구글 드라이브 '스킬 모음' 같은 곳).
화면(PySide6)·네트워크를 쓰지 않는다. git 은 읽기만(fetch·checkout 안 함). 작업반장 foreman.py 를 import 하지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
GIT_TIMEOUT = 20
ARCHIVE_TIMEOUT = 60
MAX_ZIP = 30 * 1024 * 1024            # 넘으면 SKILL.md·references/·*.py 만 담는다
WHAT_MAX = 70
WHAT_MIN = 15                         # 첫 문장이 이보다 짧으면 다음 문장까지
NOT_PUSHED = "아직 올리지 않은 스킬이라 담지 못했습니다"

# 분류: 폴더 앞머리(첫 '-' 앞) → 이름. 머리글 category 가 한글이면 그것을 쓴다.
PREFIX_CATEGORY = {
    "admin": "학교 행정",
    "classmanage": "학생 기록·평가",
    "teacher": "수업·교사 도구",
    "teacherlesson": "수업·교사 도구",
    "homepage": "홈페이지",
    "personal": "개인·생활",
    "util": "공통 유틸",
}
OTHER = "그 밖"
CATEGORY_ORDER = ["학교 행정", "학생 기록·평가", "수업·교사 도구", "홈페이지", "개인·생활", "공통 유틸", OTHER]


# ───────────────────────── git 읽기 ─────────────────────────

def _git(repo: Path, *args: str, data: bytes | None = None, timeout: int = GIT_TIMEOUT) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], input=data, capture_output=True, timeout=timeout,
                          creationflags=CREATE_NO_WINDOW)


def _out(repo: Path, *args: str, timeout: int = GIT_TIMEOUT) -> str:
    """git 출력 글(실패하면 빈 글)."""
    try:
        r = _git(repo, *args, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.decode("utf-8", "replace").strip() if r.returncode == 0 else ""


def _commit(repo: Path) -> str:
    """origin/main 의 커밋(없으면 '')."""
    return _out(repo, "rev-parse", "--verify", "-q", "origin/main^{commit}")


# ───────────────────────── SKILL.md 머리글 ─────────────────────────

_TOP_KEY = re.compile(r"^([A-Za-z_][\w-]*)\s*:(.*)$")
_BLOCK = re.compile(r"^[>|][+-]?\d*$")


def _scalar(first: str, cont: list[str]) -> str:
    """머리글 값 하나: 따옴표 둘·`>-`·`|` 덩어리·여러 줄 글 모두."""
    first = first.strip()
    rest = [c.strip() for c in cont if c.strip()]
    if _BLOCK.match(first):
        return " ".join(rest)
    text = " ".join([first, *rest]).strip()
    if text[:1] == '"':
        body = text[1:-1] if len(text) >= 2 and text.endswith('"') else text[1:]
        return body.replace('\\"', '"').replace("\\\\", "\\")
    if text[:1] == "'":
        body = text[1:-1] if len(text) >= 2 and text.endswith("'") else text[1:]
        return body.replace("''", "'")
    return text


def parse_front(text: str) -> tuple[str, str, str, str]:
    """(name, description, category, summary) — 머리글이 깨졌거나 없으면 빈 글들. yaml 없이 직접 읽는다."""
    lines = text.lstrip("\ufeff").splitlines()
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines) or lines[i].strip() != "---":
        return "", "", "", ""
    body: list[str] = []
    for line in lines[i + 1:]:
        if line.strip() == "---":
            break
        body.append(line)
    else:
        return "", "", "", ""   # 닫는 --- 가 없음 = 깨진 머리글
    entries: dict[str, tuple[str, list[str]]] = {}
    key = ""
    for line in body:
        m = _TOP_KEY.match(line) if line[:1] not in (" ", "\t", "#") else None
        if m:
            key = m.group(1)
            entries[key] = (m.group(2), [])
        elif key:
            entries[key][1].append(line)
    name = _scalar(*entries["name"]) if "name" in entries else ""
    desc = _scalar(*entries["description"]) if "description" in entries else ""
    meta = entries["metadata"][1] if "metadata" in entries else []
    return name, desc, _meta(meta, "category"), _meta(meta, "summary")


def _meta(lines: list[str], key: str) -> str:
    """metadata 아래 값 하나 — 더 깊이 들여 쓴 이어지는 줄까지."""
    for j, line in enumerate(lines):
        m = re.match(rf"^(\s+){key}\s*:(.*)$", line)
        if not m:
            continue
        cont = []
        for more in lines[j + 1:]:
            if more.strip() and len(more) - len(more.lstrip()) <= len(m.group(1)):
                break
            cont.append(more)
        return _scalar(m.group(2), cont)
    return ""


def _what(desc: str) -> str:
    """설명 첫 문장, 70자 안. "수업 비서." 처럼 너무 짧으면 다음 문장까지 잇는다(ISSUE-254)."""
    first = ""
    for sentence in re.split(r"(?<=[.!?。])\s+", desc.strip()):
        first = f"{first} {sentence}".strip()
        if len(first) >= WHAT_MIN:
            break
    return first if len(first) <= WHAT_MAX else first[:WHAT_MAX - 1].rstrip() + "…"


def _category(declared: str, folder: str) -> str:
    if re.search(r"[가-힣]", declared):
        return declared.strip()
    return PREFIX_CATEGORY.get(folder.split("-", 1)[0], OTHER)


def _row(repo_name: str, repo: Path, folder: str, text: str) -> dict:
    name, desc, declared, summary = parse_front(text)
    desc, summary = (re.sub(r"\s+", " ", t.replace("**", "")).strip() for t in (desc, summary))   # 굵게 표시는 화면에서 뺀다
    return {"id": f"{repo_name}/{folder}", "repo": repo_name, "path": repo, "dir": f"skills/{folder}",
            "name": name or folder, "what": _what(summary or desc), "desc": desc, "category": _category(declared, folder),
            "summary": summary}   # description 이 영어여도 what 은 한국어로(ISSUE-254)


def _read_blobs(repo: Path, specs: list[str]) -> dict[str, bytes]:
    """git cat-file --batch 한 번으로 여러 파일을 읽는다. 없는 것은 빠진다."""
    if not specs:
        return {}
    r = _git(repo, "cat-file", "--batch", data=("\n".join(specs) + "\n").encode("utf-8"))
    buf, pos, out = r.stdout, 0, {}
    for spec in specs:
        end = buf.find(b"\n", pos)
        if end < 0:
            break
        head = buf[pos:end].decode("utf-8", "replace")
        pos = end + 1
        parts = head.split()
        if len(parts) == 3 and parts[2].isdigit():
            size = int(parts[2])
            out[spec] = buf[pos:pos + size]
            pos += size + 1
    return out


_cache: dict[str, tuple[str, list[dict]]] = {}   # 저장소 폴더 → (스킬 폴더 목록의 git 번호들, 줄들)


def _repo_skills(repo_name: str, repo: Path) -> list[dict]:
    repo = Path(repo)
    try:
        # 폴더마다 트리 번호가 붙은 목록 — 스킬 폴더 안이 바뀌면 번호가 달라지므로 그대로 기억 열쇠가 된다(git 호출 줄이기)
        listing = _out(repo, "ls-tree", "origin/main:skills")
    except (OSError, subprocess.SubprocessError):
        listing = ""
    if listing:
        key = f"{repo_name}\n{listing}"
        hit = _cache.get(str(repo))
        if not hit or hit[0] != key:
            folders = [ln.split("\t", 1)[1] for ln in listing.splitlines() if "\t" in ln and " tree " in ln]
            specs = [f"origin/main:skills/{f}/SKILL.md" for f in folders]
            try:
                blobs = _read_blobs(repo, specs)
            except (OSError, subprocess.SubprocessError):
                blobs = {}
            rows = [_row(repo_name, repo, f, blobs[s].decode("utf-8", "replace"))
                    for f, s in zip(folders, specs) if s in blobs]
            hit = _cache[str(repo)] = (key, sorted(rows, key=lambda r: r["dir"]))
        return [dict(r) for r in hit[1]]
    rows = []   # origin/main 이 없으면 작업 폴더
    for f in sorted((repo / "skills").glob("*/SKILL.md")) if (repo / "skills").is_dir() else []:
        try:
            rows.append(_row(repo_name, repo, f.parent.name, f.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            continue
    return rows


def skills(repos: dict[str, Path]) -> list[dict]:
    """{저장소 이름: 폴더} → 스킬 줄들. path 는 저장소 폴더, dir 은 저장소 안 'skills/<폴더>'. 저장소는 동시에 읽는다."""
    if not repos:
        return []
    with ThreadPoolExecutor(max_workers=min(4, len(repos))) as pool:
        parts = list(pool.map(lambda kv: _repo_skills(*kv), repos.items()))
    return [row for part in parts for row in part]


# ───────────────────────── 프로젝트 ─────────────────────────

def projects(cfg: dict, sid: str) -> list[dict]:
    """계정 sid 의 프로젝트 줄, 최근 본 순. 같은 주소 번호의 여러 이름은 한 줄로."""
    ids = (cfg.get("project_ids") or {}).get(sid) or {}
    hist = (cfg.get("chat_history") or {}).get(sid) or {}
    if not isinstance(ids, dict):
        ids = {}
    if not isinstance(hist, dict):
        hist = {}
    recs = [r for r in hist.values() if isinstance(r, dict)]
    per_name: dict[str, dict] = {}   # 이름 → {"chats": n, "seen": 마지막}
    titles = set()
    for r in recs:
        titles.add(str(r.get("title") or ""))
        p = str(r.get("project") or "")
        if p:
            d = per_name.setdefault(p, {"chats": 0, "seen": ""})
            d["chats"] += 1
            d["seen"] = max(d["seen"], str(r.get("seen") or ""))

    def doubtful(name: str) -> bool:
        n = name.strip()
        return (len(n) > 40 or n in ("새 채팅", "Plugins")
                or (n in titles and name not in per_name))

    by_pid: dict[str, list[str]] = {}
    for name, value in ids.items():
        for pid in (value if isinstance(value, (list, tuple)) else [value]):
            if pid:
                by_pid.setdefault(str(pid), []).append(str(name))
    rows = []
    for pid, names in by_pid.items():
        ranked = sorted(names, key=lambda n: (-per_name.get(n, {}).get("chats", 0), len(n), n))
        seen = max((per_name.get(n, {}).get("seen", "") for n in names), default="")
        rows.append({"title": ranked[0], "pid": pid, "aliases": ranked[1:],
                     "chats": sum(per_name.get(n, {}).get("chats", 0) for n in names),
                     "seen": seen, "doubt": all(doubtful(n) for n in names)})
    rows.sort(key=lambda r: r["title"])
    rows.sort(key=lambda r: r["seen"], reverse=True)
    return rows


# ───────────────────────── 찾기 ─────────────────────────

def _norm(text: object) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text)).casefold())


def _flat(value: object) -> str:
    if isinstance(value, (list, tuple, set)):
        return "\x00".join(_norm(v) for v in value)
    return _norm(value if value is not None else "")


def find(text: str, items: list[dict], fields: tuple[str, ...]) -> list[dict]:
    """띄어 쓴 낱말이 모두 들어간 것(대소문자·띄어쓰기 무시, 자모 NFD 도 됨). 이름·제목에 맞은 것을 앞에."""
    words = [w for w in (_norm(w) for w in str(text or "").split()) if w]
    if not words:
        return list(items)
    name_fields = [f for f in fields if f in ("name", "title")] or list(fields[:1])
    named, other = [], []
    for it in items:
        hay = "\x01".join(_flat(it.get(f)) for f in fields)
        if all(w in hay for w in words):
            head = "\x01".join(_flat(it.get(f)) for f in name_fields)
            (named if all(w in head for w in words) else other).append(it)
    return named + other


# ───────────────────────── 써 본 작업자 ─────────────────────────

def _as_dt(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return datetime.min


def usage(sent: list[dict]) -> dict[str, list[tuple[str, str]]]:
    """보낸 글 기록 → 스킬 폴더별 최근 쓴 사람 셋과 MM-DD (foreman.skill_workers 와 같은 규칙)."""
    latest: dict[str, dict[str, datetime]] = {}
    for b in sent:
        if not b.get("ok") or not b.get("skills"):
            continue
        dt = _as_dt(b.get("dt"))
        for sk in b["skills"]:
            by_who = latest.setdefault(sk, {})
            name = str(b.get("name") or "")
            if name not in by_who or dt > by_who[name]:
                by_who[name] = dt
    out: dict[str, list[tuple[str, str]]] = {}
    for sk, by_who in latest.items():
        ranked = sorted(by_who.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)[:3]
        out[sk] = [(who, f"{dt:%m-%d}") for who, dt in ranked]
    return out


# ───────────────────────── 일 맡길 때 앞에 붙일 말 ─────────────────────────

def _zip_name(skill: dict) -> str:
    return str(skill["dir"]).rsplit("/", 1)[-1]


def reference(skills: list[dict], repo_of_target: str) -> tuple[str, list[dict]]:
    """(글 앞에 붙일 말, 파일로 붙여야 하는 스킬들). 받는 계정의 저장소와 같으면 글만, 다르면 zip 을 붙인다.
    저장소 쪽 첫 문구 `먼저 저장소의 `skills/…` 는 작업반장이 세므로 모양을 바꾸지 않는다(여럿이면 첫 스킬만 셈)."""
    same = [s for s in skills if s.get("repo") == repo_of_target]
    other = [s for s in skills if s.get("repo") != repo_of_target]
    parts = []
    if same:
        paths = [f"`{s['dir']}/SKILL.md`" for s in same]
        parts.append(f"먼저 저장소의 {paths[0] if len(paths) == 1 else ', '.join(paths[:-1]) + ' 와 ' + paths[-1]}"
                     " 를 읽고 그대로 따라 주세요.")
    if other:
        files = [f"`{_zip_name(s)}.zip`" for s in other]
        parts.append(f"붙인 {files[0] if len(files) == 1 else ', '.join(files[:-1]) + ' 와 ' + files[-1]}"
                     " 의 SKILL.md 를 먼저 읽고 그대로 따라 주세요.")
    return " ".join(parts), other


# ───────────────────────── 묶기·내보내기 ─────────────────────────

def pack(skill: dict, folder: Path, name: str | None = None) -> Path:
    """origin/main 에 든 파일만 `<이름>.zip` 으로(작업 폴더의 비밀값·결과물은 안 섞임). name 은 파일 이름을 바꿀 때만."""
    repo, d = Path(skill["path"]), str(skill["dir"])
    base = _zip_name(skill)
    name = name or base
    if not _commit(repo) or _git(repo, "cat-file", "-e", f"origin/main:{d}").returncode != 0:
        raise ValueError(NOT_PUSHED)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / f"{name}.zip"
    tmp = folder / f"{name}.zip.tmp"

    def archive(extra: list[str]) -> None:
        r = _git(repo, "archive", "--format=zip", f"--prefix={base}/", "-o", str(tmp), f"origin/main:{d}", *extra,
                 timeout=ARCHIVE_TIMEOUT)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.decode("utf-8", "replace").strip()[:200] or "git archive 실패")

    try:
        archive([])
        if tmp.stat().st_size > MAX_ZIP:   # 너무 크면 안내서·참고·코드만
            files = _out(repo, "ls-tree", "-r", "--name-only", f"origin/main:{d}").splitlines()
            keep = []
            if "SKILL.md" in files:
                keep.append("SKILL.md")
            if any(f.startswith("references/") for f in files):
                keep.append("references")
            if any(f.lower().endswith(".py") for f in files):
                keep.append("*.py")
            archive(keep)
        os.replace(tmp, final)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    return final


def _save_text(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _unchanged(repo: Path, old: str, new: str, d: str) -> bool:
    if old == new:
        return True
    try:
        return _git(repo, "diff", "--quiet", old, "origin/main", "--", d).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def export(skills: list[dict], folder: Path, progress=None) -> dict:
    """폴더에 스킬마다 zip 과 `스킬 목록.md`·`목록.json`. 그 스킬 폴더가 안 바뀌었으면 건너뜀. progress(i, 전체, 이름)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    manifest_path = folder / "목록.json"
    try:
        old = json.loads(manifest_path.read_text(encoding="utf-8"))
        entries = dict(old.get("skills") or {}) if isinstance(old, dict) else {}
    except (OSError, ValueError):
        entries = {}
    bases: dict[str, int] = {}
    for s in skills:
        bases[_zip_name(s)] = bases.get(_zip_name(s), 0) + 1
    commits: dict[str, str] = {}
    result = {"new": 0, "same": 0, "failed": []}
    for i, s in enumerate(skills):
        base = _zip_name(s)
        name = base if bases[base] == 1 else f"{s['repo']}__{base}"   # 저장소가 달라도 이름이 같으면 구분
        repo = Path(s["path"])
        try:
            commit = commits.setdefault(str(repo), _commit(repo))
            prev = entries.get(s["id"]) or {}
            if (commit and prev.get("file") == f"{name}.zip" and (folder / f"{name}.zip").is_file()
                    and prev.get("commit") and _unchanged(repo, prev["commit"], commit, s["dir"])):
                result["same"] += 1
                if prev["commit"] != commit:
                    prev["commit"] = commit   # 바뀐 게 없으니 기준만 새로 옮김
            else:
                pack(s, folder, name)
                entries[s["id"]] = {"file": f"{name}.zip", "commit": commit, "dir": s["dir"], "name": s["name"]}
                result["new"] += 1
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as e:
            result["failed"].append((s["name"] or base, str(e) or type(e).__name__))
        if progress:
            progress(i + 1, len(skills), s["name"] or base)
    made = datetime.now()
    _save_text(manifest_path, json.dumps(
        {"made": f"{made:%Y-%m-%d %H:%M}", "repos": {k: v for k, v in commits.items()}, "skills": entries},
        ensure_ascii=False, indent=1))
    _save_text(folder / "스킬 목록.md", _list_md(skills, entries, folder, made))
    return result


def _list_md(skills: list[dict], entries: dict, folder: Path, made: datetime) -> str:
    groups: dict[str, list[dict]] = {}
    for s in skills:
        e = entries.get(s["id"])
        if e and (folder / e["file"]).is_file():
            groups.setdefault(s["category"], []).append(s)
    lines = ["# 스킬 목록", "", f"만든 날: {made:%Y-%m-%d}", "",
             "원본은 저장소이고 여기는 사본입니다. 고칠 때는 저장소에서 고치고 이 폴더는 다시 만드세요.", ""]
    order = [c for c in CATEGORY_ORDER if c in groups] + sorted(c for c in groups if c not in CATEGORY_ORDER)
    for cat in order:
        lines += [f"## {cat} ({len(groups[cat])})", ""]
        for s in sorted(groups[cat], key=lambda x: x["dir"]):
            lines.append(f"- **{s['name']}** — {s['what'] or '(설명 없음)'} · `{entries[s['id']]['file']}`")
        lines.append("")
    return "\n".join(lines)


def _is_dir(path: str) -> bool:
    return os.path.isdir(path)


def drive_folder() -> Path | None:
    """구글 드라이브 데스크톱의 '스킬 모음' 자리(만들지는 않는다). 드라이브가 없으면 None."""
    roots = ["G:/내 드라이브"] + [f"{c}:/{n}" for c in "DEFHIJKLMNOPQRSTUVWXYZ" for n in ("내 드라이브", "My Drive")]
    for r in roots:
        if _is_dir(r):
            return Path(r) / "스킬 모음"
    return None


# ───────────────────────── 점검용 ─────────────────────────

def _default_repos_and_cfg() -> tuple[dict[str, Path], dict]:
    top = Path(__file__).resolve().parents[2]
    repos = {"my-skills": top}
    cfg: dict = {}
    try:   # 읽기만 — 설정 파일을 만들거나 합치지 않는다
        import config_path
        import data_paths
        local = data_paths.data_dir("util-chrome-profiles", create=False)
        for p in (config_path.shared_data_dir(local) / "config.json", local / "config.json"):
            if p.is_file():
                cfg = json.loads(p.read_text(encoding="utf-8"))
                break
    except Exception:
        cfg = {}
    parts = [x.strip().strip('"') for v in (cfg.get("group_repos") or {}).values() for x in str(v or "").split(";")]
    for part in parts:   # 한 그룹에 ';' 로 여럿일 수 있다
        p = Path(os.path.expandvars(part)) if part else None
        if p and not p.is_absolute():
            p = top.parent / p
        if p and p.is_dir() and all(p.resolve() != r.resolve() for r in repos.values()):
            repos[p.name] = p
    return repos, cfg


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    query = " ".join(sys.argv[1:])
    repos, cfg = _default_repos_and_cfg()
    t0 = time.perf_counter()
    rows = skills(repos)
    took = time.perf_counter() - t0
    rows = find(query, rows, ("name", "dir", "what", "desc", "summary", "category")) if query else rows
    print(f"스킬 {len(rows)}개 (저장소 {len(repos)}곳, {took:.2f}초)")
    for cat in CATEGORY_ORDER + sorted({r["category"] for r in rows} - set(CATEGORY_ORDER)):
        mine = [r for r in rows if r["category"] == cat]
        if not mine:
            continue
        print(f"\n[{cat}] {len(mine)}개")
        for r in mine:
            print(f"- {r['id']} — {r['what'] or '(설명 없음)'}")
    accounts = sorted((cfg.get("project_ids") or {}))
    if accounts:
        print("\n[프로젝트]")
        for sid in accounts:
            ps = projects(cfg, sid)
            print(f"- {sid}: {len(ps)}개 (의심 {sum(p['doubt'] for p in ps)})")


if __name__ == "__main__":
    main()
