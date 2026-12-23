"""병합을 기다리는 계정에 '합쳐졌다'를 알리기 (ISSUE-194) — 순수 판단 + GitLab 읽기.

Qt·win32 를 부르지 않는다. 답 글이 아니라 GitLab 의 실제 상태(merged_at)만 믿는다.
공개 저장소라 로그인 없이 읽는다. 기다린다고 적은 번호만 하나씩 묻는다(목록을 훑지 않음).
"""
from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

# 그룹 → GitLab 프로젝트. 옵시디언은 비공개이고 한 사람이 병합·기록까지 하므로 뺌.
PROJECTS = {"홈페이지": "changsu423/homepage", "투자": "changsu423/invest"}
MAX_CHECKS = 6          # 한 번에 물어볼 MR 수
KEEP = 300              # 기억해 둘 줄 수

_REF_RE = re.compile(r"(?<![A-Za-z0-9_])MR\s*!?\s*(\d{1,5})(?!\d)|(?<![A-Za-z0-9_&!])!(\d{1,5})(?!\d)", re.I)
_WAIT_RE = re.compile(r"올렸|올림|올려\s*(?:뒀|두었|놓)|기다|대기|합쳐\s*(?:주|달|지면|야)|합치기만|합치면|합칠|병합\s*(?:요청|전|되면|해\s*주)|검토\s*(?:요청|부탁|해\s*주|통과|중)|머지\s*(?:요청|전|되면|해\s*주)")
_DONE_RE = re.compile(r"합쳤|합쳐졌|합침|병합했|병합됐|병합되었|병합\s*완료|머지했|머지됐|머지\s*완료")


def waiting_mrs(text: str) -> list[int]:
    """마지막 답 끝부분에서 '아직 안 합쳐져 기다리는' MR 번호. 같은 줄에 기다리는 말이 있고 합쳤다는 말이 없는 것만."""
    out: list[int] = []
    done: set[int] = set()
    for line in re.split(r"\n|(?<=[.!?。])\s+(?=\S)", (text or "")[-1500:]):
        nums = [int(m.group(1) or m.group(2)) for m in _REF_RE.finditer(line)]
        if not nums:
            continue
        if _DONE_RE.search(line):
            done.update(nums)
        elif _WAIT_RE.search(line):
            out += [n for n in nums if n not in out]
    return [n for n in out if n not in done]


def text_mark(text: str) -> str:
    return hashlib.sha1(" ".join((text or "").split())[-1500:].encode("utf-8")).hexdigest()[:12]


def parse_time(value: str) -> float:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()


def fetch_mr(project: str, iid: int, opener=None) -> dict:
    """{'state', 'merged_at'(초 또는 None)}."""
    url = f"https://gitlab.com/api/v4/projects/{urllib.parse.quote(project, safe='')}/merge_requests/{int(iid)}"
    req = urllib.request.Request(url, headers={"User-Agent": "merge-watch"})
    with (opener or urllib.request.urlopen)(req, timeout=15) as r:
        data = json.loads(r.read().decode("utf-8"))
    at = data.get("merged_at")
    return {"state": str(data.get("state") or ""), "merged_at": parse_time(at) if at else None}


def merged_text(iid: int, merged_at: float) -> str:
    when = datetime.fromtimestamp(merged_at).strftime("%H:%M")
    return (f"MR !{iid} 이(가) {when} 에 main 에 합쳐졌습니다(GitLab 에서 확인). "
            "이 병합을 기다리던 일이 있으면 main 을 새로 읽고 이어서 하고, 빠진 기록(일지·작업판)이 있으면 마저 적어 주세요. "
            "더 할 것이 없으면 '확인'이라고만 답하고 멈추세요.")


class MergeMemory:
    """기다리기 시작한 때와 이미 알린 것. 매니저를 다시 켜도 이어지게 파일에 둔다(이 PC 전용)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        rows = data.get("rows") if isinstance(data, dict) else None
        self.rows: dict[str, dict] = {k: v for k, v in rows.items() if isinstance(v, dict)} if isinstance(rows, dict) else {}

    @staticmethod
    def key(sid: str, project: str, iid: int) -> str:
        return f"{sid}|{project}!{iid}"

    def note(self, sid: str, project: str, iid: int, mark: str, since: float) -> dict:
        """이 답이 기다리기 시작한 때. 같은 답이면 처음 본 때를 지킨다(다시 켜면 화면 기록의 때가 새로 시작하므로)."""
        k = self.key(sid, project, iid)
        row = self.rows.get(k)
        if row is None or (row.get("mark") != mark and not row.get("told")):
            row = self.rows[k] = {"mark": mark, "since": float(since)}
        return row

    def save(self) -> None:
        if len(self.rows) > KEEP:
            self.rows = dict(list(self.rows.items())[-KEEP:])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"rows": self.rows}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)


def check(waits: list[dict], fetch=fetch_mr) -> dict[tuple[str, int], dict]:
    """기다리는 것들의 실제 상태 {(project, iid): {...}}. 못 읽은 것은 빼고 다음에 다시."""
    out: dict[tuple[str, int], dict] = {}
    for w in waits:
        k = (w["project"], w["iid"])
        if k in out or len(out) >= MAX_CHECKS:
            continue
        try:
            out[k] = fetch(*k)
        except (OSError, ValueError, urllib.error.URLError):
            continue
    return out


def verdict(row: dict, state: dict | None) -> str:
    """'tell' 알림 · 'settled' 알릴 것 없음 · '' 더 기다림."""
    if row.get("told") or row.get("settled"):
        return "settled"
    if not state:
        return ""
    if state["state"] == "merged" and state["merged_at"]:
        return "tell" if state["merged_at"] > row["since"] else "settled"   # 답보다 먼저 합쳐졌으면 그 답이 이미 알고 쓴 것
    return "settled" if state["state"] == "closed" else ""
