"""지시서 파일 읽기·상태 표시 바꾸기 (ISSUE-186, 조각 4).

순수 함수와 파일 읽기/바꾸기만 둔다. 화면·git·AI 는 부르지 않는다.
"""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

STATES = ("대기", "하는 중", "검토 기다림", "멈춤")
MAX_READ_CHARS = 10_000

_HEADER_RE = re.compile(
    r"^<!--\s*맡김:\s*(검토 기다림|하는 중|대기|멈춤)(?:\s+(.*?))?\s*-->$"
)
_ANY_HEADER_RE = re.compile(r"^<!--\s*맡김:\s*.*?-->$")
_TITLE_RE = re.compile(r"^# ([^\r\n]+)", re.MULTILINE)
_BRANCH_IN_TEXT_RE = re.compile(r"가지\s*`([^`\r\n]+)`")
_BRANCH_NAME_RE = re.compile(r"^task/[A-Za-z0-9._-]+$")
_AFTER_RE = re.compile(r"ISSUE-(\d+)\s*(?:이\(가\)|이|가)\s*main\s*에\s*들어간\s*뒤")


def parse_header(first_line: str) -> tuple[str, str] | None:
    """첫 줄에서 (state, note) 를 뽑는다. 정해진 상태 표시가 없으면 None."""
    line = str(first_line or "").lstrip("\ufeff").rstrip("\r\n")
    m = _HEADER_RE.fullmatch(line)
    if not m:
        return None
    return m.group(1), (m.group(2) or "").strip()


def validate_branch(branch: str) -> str:
    """`task/[A-Za-z0-9._-]+` 꼴만 허락하고, 그 밖은 ValueError."""
    text = str(branch or "")
    if not _BRANCH_NAME_RE.fullmatch(text):
        raise ValueError(f"허용되지 않는 가지 이름: {branch!r}")
    tail = text.split("/", 1)[1]
    if tail in (".", "..") or ".." in tail:
        raise ValueError(f"허용되지 않는 가지 이름: {branch!r}")
    return text


def tree_path(repo: str | Path, branch: str) -> Path:
    """<저장소 옆>/my-skills-wt-<가지 끝 이름>. 가지 이름이 틀리면 ValueError."""
    clean = validate_branch(branch)
    tail = clean.split("/", 1)[1]
    repo_path = Path(repo).resolve()
    return repo_path.parent / f"my-skills-wt-{tail}"


def parse_brief(text: str, path: str | Path = "") -> dict | None:
    """지시서 앞부분 글에서 항목 dict 를 만든다. 첫 줄 표시가 없으면 None."""
    if not text:
        return None
    first_line = text.split("\n", 1)[0]
    parsed = parse_header(first_line)
    if parsed is None:
        return None
    state, note = parsed
    title_m = _TITLE_RE.search(text)
    fallback = Path(path).stem if path else ""
    title = title_m.group(1).strip() if title_m else fallback
    branch_m = _BRANCH_IN_TEXT_RE.search(text)
    branch = branch_m.group(1).strip() if branch_m else ""
    after_m = _AFTER_RE.search(text)
    after = int(after_m.group(1)) if after_m else 0
    return {
        "path": Path(path) if path else Path(),
        "title": title,
        "state": state,
        "branch": branch,
        "after": after,
        "note": note,
    }


def scan(folder: str | Path) -> list[dict]:
    """폴더 안 `*.md` 의 앞 1만 자만 읽어 맡김 표시가 있는 지시서 목록을 돌려준다."""
    root = Path(folder)
    if not root.is_dir():
        return []
    out: list[dict] = []
    try:
        entries = sorted(root.glob("*.md"))
    except OSError:
        return []
    for p in entries:
        if not p.is_file():
            continue
        try:
            with p.open("r", encoding="utf-8") as f:
                text = f.read(MAX_READ_CHARS)
        except (OSError, UnicodeDecodeError):
            continue
        item = parse_brief(text, p)
        if item is not None:
            out.append(item)
    return out


def set_state(path: str | Path, state: str, note: str = "") -> str:
    """첫 줄의 맡김 표시만 바꾸고 나머지 바이트(줄바꿈 `\r\n` 포함)는 건드리지 않는다."""
    if state not in STATES:
        raise ValueError(f"허용되지 않는 상태: {state!r}")
    clean_note = " ".join(str(note or "").split()).replace("-->", "->")
    header = f"<!-- 맡김: {state} {clean_note} -->" if clean_note else f"<!-- 맡김: {state} -->"

    target = Path(path)
    raw = target.read_bytes()
    parts = raw.split(b"\n", 1)
    first_line = parts[0]
    rest = parts[1] if len(parts) == 2 else b""
    sep = b"\n" if len(parts) == 2 else b""

    bom = b"\xef\xbb\xbf" if first_line.startswith(b"\xef\xbb\xbf") else b""
    first_body = first_line[len(bom):]
    eol = b"\r" if first_body.endswith(b"\r") else b""

    try:
        first_text = first_body.rstrip(b"\r").decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"첫 줄을 UTF-8 로 읽지 못했습니다: {target}") from exc
    if not _ANY_HEADER_RE.fullmatch(first_text):
        raise ValueError(f"첫 줄에 맡김 표시가 없습니다: {target}")

    new_raw = bom + header.encode("utf-8") + eol + sep + rest
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(new_raw)
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    return header
