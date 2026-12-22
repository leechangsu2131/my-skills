"""Codex 앱(데스크톱·VS Code)에서 돈 작업반장 대화를 읽는다 — 총괄·선생님이 바퀴를 평가하고 '이어 갈지 새 대화일지' 정할 때(ISSUE-047).

    python codex_log.py                 최근 대화 목록(시각·제목·토큰·끝난 모양·대화 크기)
    python codex_log.py show [번호|id]  한 대화(기본: 가장 최근) — 선생님 말·작업반장 말·작업반장 명령·끝난 모양·이어 갈지
    python codex_log.py --all           작업반장 아닌 대화도 목록에

Codex 앱은 대화 목록을 ~/.codex/state_5.sqlite(threads 표)에, 대화 내용을 ~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl 에 둔다.
공개 형식이 아니다 — 앱이 바뀌어 못 읽으면 `show` 의 '못 읽음' 줄부터 보고 칸 이름을 다시 찾는다. 읽기만 한다(복사·수정 없음).
대화 글은 학생 정보가 섞일 수 있어 화면에만 보이고 어디에도 저장하지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

CODEX_HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
FOREMAN_WORDS = ("foreman", "작업반장", "한바퀴", "한 바퀴")
NEW_CHAT_RATIO = 0.4   # 대화 크기(마지막 요청 입력)가 창의 40%를 넘으면 새 대화 — 끊겼어도(선생님 12-15, ISSUE-053)
BIG_OUTPUT_CHARS = 10_000   # 명령 출력 1만 자 넘으면 '큰 출력'에 모음(ISSUE-055)
USAGE_LIMIT = re.compile(r"usage limit|rate limit|사용량", re.I)


def _db() -> Path:
    found = sorted(CODEX_HOME.glob("state_*.sqlite"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))
    if not found:
        sys.exit(f"Codex 앱 대화 목록을 못 찾음: {CODEX_HOME}\\state_*.sqlite")
    return found[-1]


def threads(limit: int = 15, all_: bool = False) -> list[dict]:
    con = sqlite3.connect(f"file:{_db().as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute("select * from threads where archived = 0 order by updated_at desc limit 200")]
    con.close()
    if not all_:
        rows = [r for r in rows if any(w in (r.get("title") or "") + (r.get("first_user_message") or "") for w in FOREMAN_WORDS)]
    return rows[:limit]


def _path(row: dict) -> Path:
    return Path(str(row.get("rollout_path") or "").replace("\\\\?\\", ""))


def read_rollout(path: Path) -> dict:
    """rollout 한 개 → 요약 dict. 모르는 줄은 건너뜀."""
    out = {"user": [], "agent": [], "cmds": [], "output_chars": 0, "big_outputs": [], "end": "", "end_error": "",
           "last_input": 0, "window": 0, "total_input": 0, "accounts": [], "bad": 0, "start": "", "last": ""}
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        out["end"] = f"못 읽음({exc})"
        return out
    for line in lines:
        try:
            o = json.loads(line)
        except ValueError:
            out["bad"] += 1
            continue
        t, pl = o.get("timestamp", ""), o.get("payload") or {}
        out["start"] = out["start"] or t
        out["last"] = t or out["last"]
        typ = pl.get("type")
        if o.get("type") == "session_meta" or typ == "session_meta":
            acc = pl.get("creator_account_id")
            if acc and acc not in out["accounts"]:
                out["accounts"].append(acc)
        if typ == "token_count" and pl.get("info"):
            info = pl["info"]
            out["last_input"] = (info.get("last_token_usage") or {}).get("input_tokens", 0) or out["last_input"]
            out["total_input"] = (info.get("total_token_usage") or {}).get("input_tokens", 0) or out["total_input"]
            out["window"] = info.get("model_context_window") or out["window"]
        elif typ == "item_completed":
            item = pl.get("item") or {}
            kind = item.get("type")
            if kind == "UserMessage":
                text = _text(item)
                if text and not text.startswith(("<", "# AGENTS")):
                    out["user"].append((t, text))
            elif kind == "AgentMessage":
                text = _text(item)
                if text:
                    out["agent"].append((t, text))
            elif kind == "CommandExecution":
                cmd = item.get("command")
                cmd = cmd[-1] if isinstance(cmd, list) and cmd else str(cmd or "")
                raw_out = item.get("aggregated_output") or ""
                out_len = len(raw_out) if isinstance(raw_out, str) else len(str(raw_out))
                out["cmds"].append((t, cmd, item.get("exit_code")))
                out["output_chars"] += out_len
                if out_len > BIG_OUTPUT_CHARS:
                    out["big_outputs"].append((out_len, t, cmd))
        elif typ == "task_complete":
            err = (pl.get("error") or {}).get("message", "") if isinstance(pl.get("error"), dict) else str(pl.get("error") or "")
            out["end"] = "사용량 끊김" if err and USAGE_LIMIT.search(err) else ("오류로 끝남" if err else "끝남")
            out["end_error"] = err
        elif typ == "task_started":
            out["end"] = "도는 중"
        elif typ == "turn_aborted":
            out["end"] = "멈춤(사용자 중단)"
    return out


def _text(item: dict) -> str:
    if isinstance(item.get("text"), str):
        return item["text"].strip()
    parts = item.get("content") or []
    return "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()


def _local(ts: str) -> str:
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().strftime("%m-%d %H:%M")
    except ValueError:
        return ts[:16]


def advice(s: dict, row: dict, now: datetime | None = None) -> str:
    """이어 갈지 새 대화일지 한 줄(references/handoff.md '대화 이어 가기', 선생님 12-15)."""
    now = now or datetime.now()
    size = s["last_input"] / s["window"] if s["window"] else 0
    when = datetime.fromtimestamp(row.get("updated_at") or 0) if row.get("updated_at") else now
    if size > NEW_CHAT_RATIO:   # 끊겼어도 40% 넘으면 새 대화(ISSUE-053)
        return f"→ 새 대화: 대화 크기가 창의 {size:.0%} — 이어 가면 요청마다 이만큼 다시 읽어 사용량이 빨리 닳음."
    if s["end"] == "사용량 끊김":
        return "→ 이어 가기: 바퀴 도중 끊김 — 다른 계정으로 로그인해 같은 대화에서 '이어서'(맥락 그대로)."
    if when.date() != now.date():
        return "→ 새 대화: 날이 바뀜 — 이어받기는 brief·report 로."
    return "→ 이어 가도 됨: 대화가 작고 같은 날 — 선생님과 주고받은 결정이 대화에만 있으면 이어 가는 게 낫다."


def cmd_list(all_: bool) -> None:
    rows = threads(15, all_)
    if not rows:
        print("작업반장 대화가 없음 — --all 로 모든 대화")
        return
    for i, r in enumerate(rows, 1):
        s = read_rollout(_path(r))
        size = f"{s['last_input'] / s['window']:.0%}" if s["window"] else "?"
        print(f"{i:2}. {datetime.fromtimestamp(r['updated_at']):%m-%d %H:%M} · {s['end'] or '?':8} · 크기 {size:>4} · "
              f"입력 누적 {s['total_input'] / 1e6:5.1f}M · 명령 {len(s['cmds']):3} · {(r.get('title') or '')[:40]}")
    print("\n자세히: python codex_log.py show <번호>")


def cmd_show(key: str, all_: bool) -> None:
    rows = threads(50, all_ or not key.isdigit())
    row = (rows[int(key) - 1] if key.isdigit() and 0 < int(key) <= len(rows) else
           next((r for r in rows if r["id"].startswith(key)), None)) if key else (rows[0] if rows else None)
    if not row:
        sys.exit("그 대화를 못 찾음 — 목록: python codex_log.py")
    s = read_rollout(_path(row))
    print(f"# {row.get('title')}\n{_path(row)}")
    print(f"{_local(s['start'])} ~ {_local(s['last'])} · {s['end'] or '?'} · 명령 {len(s['cmds'])} · "
          f"대화 크기 {s['last_input']:,}/{s['window']:,} · 입력 누적 {s['total_input']:,}"
          + (f" · 계정 {len(s['accounts'])}개" if len(s["accounts"]) > 1 else ""))
    if s["end_error"]:
        print("끝난 까닭: " + s["end_error"][:160])
    if s["bad"]:
        print(f"못 읽은 줄 {s['bad']}개(형식이 바뀌었을 수 있음)")
    print("\n## 선생님 말")
    for t, x in s["user"]:
        print(f"- {_local(t)} {x[:200]}")
    print("\n## 작업반장 명령(foreman.py·git·gh)")
    for t, c, code in s["cmds"]:
        m = re.search(r"(foreman\.py|handoff\.py|git |gh |glab )[^;|\n]{0,110}", c)
        if m:
            print(f"- {_local(t)} {m.group(0).strip()}" + (f"  ✗{code}" if code not in (0, "0", None) else ""))
    print("\n## 큰 출력")
    for n, t, c in sorted(s["big_outputs"], key=lambda x: -x[0])[:5]:
        print(f"- {_local(t)} · {n:,}자 · {' '.join(c.split())[:80]}")
    print(f"명령 출력 합 {s['output_chars'] / 10000:.1f}만 자")
    print("\n## 작업반장 말(마지막 5)")
    for t, x in s["agent"][-5:]:
        print(f"- {_local(t)} {x[:300]}")
    print("\n" + advice(s, row))


def main(argv: list[str]) -> None:
    all_ = "--all" in argv
    args = [a for a in argv if a != "--all"]
    if args and args[0] in ("-h", "--help"):
        print(__doc__)
    elif args and args[0] == "show":
        cmd_show(args[1] if len(args) > 1 else "", all_)
    else:
        cmd_list(all_)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(sys.argv[1:])
