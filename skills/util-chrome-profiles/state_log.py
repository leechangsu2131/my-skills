"""상태 기록 (ISSUE-064): 교사가 "아까 173 이 이상했다"처럼 말만 해도 Claude Code 가 기록을 보고 바로 파악하게.

- 1분마다 창별 상태(현황판 카드에서 고른 몇 칸)를 `data_dir()/state/날짜.jsonl` 에 적는다. 바뀐 창만 적고 10분마다 한 번은
  전부 적어 줄 수를 줄인다(하루 수 MB 이하). 3일 지난 파일은 지운다.
- 10분마다 미리보기 모음 그림(`state/previews/날짜-시각.jpg`)을 남기고 24시간 지난 그림은 지운다 — 매니저 쪽(Qt)에서 만든다.
- 페이지 글은 적지 않는다(창 제목·대화 제목·상태만). 모두 이 PC 의 데이터 폴더(저장소 밖)에 둔다.

    python state_log.py                 지난 1시간, 창별로 상태가 바뀐 때만
    python state_log.py --hours 12 --name 173
    python state_log.py --at 05:40      그 시각에 가장 가까운 전체 기록 한 벌(+ 가까운 미리보기 그림 경로)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

KEEP_DAYS = 3
KEEP_PREVIEW_HOURS = 24
FULL_EVERY = 600
FIELDS = ("name", "group", "worker", "open", "status", "kind", "kind_note", "chat_title", "pause", "blocked", "rec")


def state_dir() -> Path:
    sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
    from skill_env import data_dir
    return data_dir("util-chrome-profiles") / "state"


def rows_from_state(state: dict, extra: dict[int, dict] | None = None) -> dict[str, dict]:
    """현황판 데이터(dashboard_state) → {카드 key: 줄}. extra = 창 번호별 덧붙일 것(최소화·맨 앞 등)."""
    out = {}
    for g in state.get("groups", []):
        for c in g.get("cards", []):
            row = {k: c.get(k) for k in FIELDS if k != "group"}
            row["group"] = g.get("name", "")
            row["hwnd"] = c.get("hwnd") or 0
            row.update((extra or {}).get(row["hwnd"], {}))
            out[c.get("key", "")] = {k: v for k, v in row.items() if v not in (None, "", [], False, 0) or k == "open"}
    return out


class StateLog:
    def __init__(self, root: Path | None = None):
        self.root = root
        self.last: dict[str, dict] = {}
        self.last_full = 0.0

    def dir(self) -> Path:
        return self.root or state_dir()

    def write(self, rows: dict[str, dict], top: dict | None = None, now: float | None = None) -> int:
        """바뀐 줄만(10분마다 전부) 적는다. 적은 창 수."""
        now = now or time.time()
        full = now - self.last_full >= FULL_EVERY
        changed = {k: v for k, v in rows.items() if full or self.last.get(k) != v}
        gone = [k for k in self.last if k not in rows]
        if not changed and not gone:
            return 0
        d = self.dir()
        d.mkdir(parents=True, exist_ok=True)
        rec = {"t": datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M:%S"), "full": full, "w": changed}
        if gone:
            rec["gone"] = gone
        if top:
            rec.update(top)
        with open(d / f"{datetime.fromtimestamp(now):%Y-%m-%d}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.last = dict(rows)
        if full:
            self.last_full = now
            self.prune(now)
        return len(changed)

    def prune(self, now: float) -> None:
        d = self.dir()
        for f in d.glob("*.jsonl"):
            if now - f.stat().st_mtime > KEEP_DAYS * 86400:
                f.unlink(missing_ok=True)
        for f in (d / "previews").glob("*.jpg"):
            if now - f.stat().st_mtime > KEEP_PREVIEW_HOURS * 3600:
                f.unlink(missing_ok=True)


def read_records(root: Path, since: datetime) -> list[dict]:
    out = []
    day = since.date()
    while day <= datetime.now().date():
        f = root / f"{day:%Y-%m-%d}.jsonl"
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get("t", "") >= since.strftime("%Y-%m-%d %H:%M:%S"):
                    out.append(rec)
        day += timedelta(days=1)
    return out


def _short(row: dict) -> str:
    parts = [("열림" if row.get("open") else "닫힘"), row.get("status") or "", row.get("kind_note") or row.get("kind") or "",
             row.get("chat_title") or "", row.get("pause") or "", ("🚧 " + row["blocked"]) if row.get("blocked") else "",
             ("최소화" if row.get("min") else ""), ("못 읽음" if row.get("kind") == "unread" else "")]
    return " | ".join(p for p in parts if p)


def main(argv: list[str]) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hours", type=float, default=1)
    ap.add_argument("--name", default="", help="창 이름(카드 이름)에 든 글자")
    ap.add_argument("--at", default="", help="HH:MM 또는 'YYYY-MM-DD HH:MM' — 그때 가장 가까운 전체 기록")
    a = ap.parse_args(argv)
    root = state_dir()
    if a.at:
        when = datetime.strptime(a.at if len(a.at) > 5 else f"{datetime.now():%Y-%m-%d} {a.at}", "%Y-%m-%d %H:%M")
        recs = [r for r in read_records(root, when - timedelta(minutes=15)) if r.get("full")]
        if not recs:
            print("그 무렵 전체 기록이 없습니다.")
            return
        rec = min(recs, key=lambda r: abs(datetime.strptime(r["t"], "%Y-%m-%d %H:%M:%S") - when))
        print(f"[{rec['t']}] 브라우저: {rec.get('browsers', '')}")
        for k, row in rec["w"].items():
            if a.name in (row.get("name") or ""):
                print(f"  {row.get('group', '')}/{row.get('name', '')}: {_short(row)}")
        shots = sorted((root / "previews").glob("*.jpg"), key=lambda f: abs(f.stat().st_mtime - when.timestamp()))
        if shots:
            print("미리보기 모음:", shots[0])
        return
    last: dict[str, str] = {}
    for rec in read_records(root, datetime.now() - timedelta(hours=a.hours)):
        for k, row in rec["w"].items():
            if a.name not in (row.get("name") or ""):
                continue
            s = _short(row)
            if last.get(k) != s:
                print(f"{rec['t'][5:16]} {row.get('name', '')}: {s}")
                last[k] = s
        for k in rec.get("gone", []):
            if k in last:
                print(f"{rec['t'][5:16]} {k}: 목록에서 빠짐")
                last.pop(k)


if __name__ == "__main__":
    main(sys.argv[1:])
