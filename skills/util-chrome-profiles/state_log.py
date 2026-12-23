"""상태 기록 (ISSUE-064): 교사가 "아까 173 이 이상했다"처럼 말만 해도 Claude Code 가 기록을 보고 바로 파악하게.

- 1분마다 창별 상태(현황판 카드에서 고른 몇 칸)를 `data_dir()/state/날짜.jsonl` 에 적는다. 바뀐 창만 적고 10분마다 한 번은
  전부 적어 줄 수를 줄인다(하루 수 MB 이하). 3일 지난 파일은 지운다.
- 10분마다 미리보기 모음 그림(`state/previews/날짜-시각.jpg`)을 남기고 24시간 지난 그림은 지운다 — 매니저 쪽(Qt)에서 만든다.
- 페이지 글은 적지 않는다(창 제목·대화 제목·상태만). 모두 이 PC 의 데이터 폴더(저장소 밖)에 둔다.

    python state_log.py                 지난 1시간, 창별로 상태가 바뀐 때만
    python state_log.py --hours 12 --name 173
    python state_log.py --at 05:40      그 시각에 가장 가까운 전체 기록 한 벌(+ 가까운 미리보기 그림 경로)
    python state_log.py --numbers       날짜별 하루 숫자(hours·run·ask·done·run<=1)와 전체 평균
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

KEEP_DAYS = 3
KEEP_PREVIEW_HOURS = 24
FULL_EVERY = 600
FIRST_GAP = 60.0
MAX_GAP = 120.0
NUMBERS_CSV = "numbers.csv"
NUMBERS_FIELDS = ("date", "hours", "run", "ask", "done", "run_le1")
_DAY_FILE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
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


def read_day_records(root: Path, up_to_date: str | None = None) -> list[dict]:
    """root 아래 날짜.jsonl(YYYY-MM-DD.jsonl) 파일들을 날짜 순으로 모두 읽는다."""
    out: list[dict] = []
    if not root.exists():
        return out
    for f in sorted(root.glob("*.jsonl")):
        if not _DAY_FILE_RE.match(f.stem):
            continue
        if up_to_date and f.stem > up_to_date:
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                out.append(rec)
    return out


def daily_numbers(rows) -> list[dict]:
    """상태 기록 줄(dict 목록)에서 날짜별 하루 숫자를 계산한다(ISSUE-183).

    줄마다 앞 줄과의 시간 차(초, 최대 120, 첫 줄은 60)를 무게로,
    그 줄을 반영한 뒤 open 이고 그룹이 있고 '미분류' 가 아닌 창의 kind 수를 센다.
    날이 바뀌어도 상태는 이어진다.
    """
    state: dict[str, dict] = {}
    prev_ts: datetime | None = None
    buckets: dict[str, list[float]] = {}
    for rec in rows:
        if not isinstance(rec, dict):
            continue
        t_str = rec.get("t")
        if not isinstance(t_str, str):
            continue
        try:
            ts = datetime.strptime(t_str, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        weight = FIRST_GAP if prev_ts is None else min(max((ts - prev_ts).total_seconds(), 0.0), MAX_GAP)
        prev_ts = ts
        w = rec.get("w") or {}
        if rec.get("full"):
            state = {k: v for k, v in w.items() if isinstance(v, dict)}
        else:
            for k, v in w.items():
                if v is None:
                    state.pop(k, None)
                elif isinstance(v, dict):
                    state[k] = v
            for k in rec.get("gone") or ():
                state.pop(k, None)
        run = ask = done = 0
        for v in state.values():
            if not v.get("open"):
                continue
            group = v.get("group")
            if not group or group == "미분류":
                continue
            kind = v.get("kind")
            if kind == "run":
                run += 1
            elif kind == "ask":
                ask += 1
            elif kind == "done":
                done += 1
        day = ts.strftime("%Y-%m-%d")
        b = buckets.setdefault(day, [0.0, 0.0, 0.0, 0.0, 0.0])
        b[0] += weight
        b[1] += run * weight
        b[2] += ask * weight
        b[3] += done * weight
        if run <= 1:
            b[4] += weight
    out = []
    for day in sorted(buckets):
        total_w, sum_run, sum_ask, sum_done, le1_w = buckets[day]
        if total_w <= 0:
            continue
        out.append({
            "date": day,
            "hours": total_w / 3600.0,
            "run": sum_run / total_w,
            "ask": sum_ask / total_w,
            "done": sum_done / total_w,
            "run_le1": le1_w / total_w,
        })
    return out


def append_daily_numbers_csv(root: Path, target_date: str) -> dict | None:
    """target_date 까지 아직 안 적힌 날의 숫자를 root/numbers.csv 에 덧붙인다(주말에 꺼 두면 금요일이 빠지지 않게).

    새로 쓴 것이 없으면 None, 있으면 그중 마지막 날 dict.
    """
    csv_path = root / NUMBERS_CSV
    written: set[str] = set()
    if csv_path.exists():
        try:
            with csv_path.open("r", encoding="utf-8", newline="") as f:
                for row in csv.reader(f):
                    if row:
                        written.add(row[0])
        except OSError:
            return None
    days = daily_numbers(read_day_records(root, up_to_date=target_date))
    new = [d for d in days if d["date"] not in written]
    if not new:
        return None
    root.mkdir(parents=True, exist_ok=True)
    need_header = not csv_path.exists() or csv_path.stat().st_size == 0
    with csv_path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if need_header:
            writer.writerow(NUMBERS_FIELDS)
        for d in new:
            writer.writerow([d["date"], *(f"{d[k]:.2f}" for k in NUMBERS_FIELDS[1:])])
    return new[-1]


def format_numbers_table(days: list[dict]) -> str:
    """날짜별 하루 숫자 목록과 맨 아래 전체 평균(시간 가중) 표를 만든다."""
    if not days:
        return "기록이 없습니다."
    lines = [f"{'날짜':<8} {'시간':>4} {'run':>6} {'ask':>6} {'done':>6} {'run<=1':>7}"]
    for d in days:
        lines.append(
            f"{d['date']:<10} {d['hours']:>6.2f} {d['run']:>6.2f} {d['ask']:>6.2f} {d['done']:>6.2f} {d['run_le1']:>7.2f}"
        )
    total_h = sum(d["hours"] for d in days)
    avg_run = sum(d["run"] * d["hours"] for d in days) / total_h
    avg_ask = sum(d["ask"] * d["hours"] for d in days) / total_h
    avg_done = sum(d["done"] * d["hours"] for d in days) / total_h
    avg_le1 = sum(d["run_le1"] * d["hours"] for d in days) / total_h
    lines.append(f"{'전체 평균':<6} {total_h:>6.2f} {avg_run:>6.2f} {avg_ask:>6.2f} {avg_done:>6.2f} {avg_le1:>7.2f}")
    return "\n".join(lines)


def _short(row: dict) -> str:
    parts = [("열림" if row.get("open") else "닫힘"), row.get("status") or "", row.get("kind_note") or row.get("kind") or "",
             row.get("chat_title") or "", row.get("pause") or "", ("🚧 " + row["blocked"]) if row.get("blocked") else "",
             ("최소화" if row.get("min") else ""), ("못 읽음" if row.get("kind") == "unread" else "")]
    return " | ".join(p for p in parts if p)


def main(argv: list[str]) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hours", type=float, default=1)
    ap.add_argument("--name", default="", help="창 이름(카드 이름)에 든 글자")
    ap.add_argument("--at", default="", help="HH:MM 또는 'YYYY-MM-DD HH:MM' — 그때 가장 가까운 전체 기록")
    ap.add_argument("--numbers", action="store_true", help="날짜별 하루 숫자와 전체 평균")
    a = ap.parse_args(argv)
    root = state_dir()
    if a.numbers:
        print(format_numbers_table(daily_numbers(read_day_records(root))))
        return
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
