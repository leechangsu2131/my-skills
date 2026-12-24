"""잘못 읽은 진짜 답을 모아 두고, 판정을 고칠 때마다 전부 다시 돌린다 (ISSUE-231).

'끝남·내 답 필요·새 일 받기' 판정을 열 번 넘게 고쳤는데, 고칠 때마다 그날 본 답만 맞춰 앞에서 맞던 것이 다시 틀렸다.
답에는 하던 일이 그대로 적혀 있어 저장소가 아니라 두 PC 공유 폴더(config.json 옆 `reply-cases.jsonl`)에 둔다.

    python reply_cases.py check                      # 모아 둔 답을 모두 다시 판정 (틀리면 끝값 1)
    python reply_cases.py show 163                   # 켜진 매니저가 읽은 163 의 답과 지금 판정
    python reply_cases.py add 163 --want 상태=끝남 --want 새일=예 --why "인사말만 남음" --issue 229
    python reply_cases.py add 163 --report 20261225-051200 --want …    # 신고 묶음(replies.json)에 남은 그때 답으로
    python reply_cases.py list

--want 로 적을 수 있는 것(확실한 것만, 여러 번):
    상태=끝남|내 답 필요 · 새일=예|아니오 · 맺음=finished|asking|midway|없음('!midway' = 그것만 아니면 됨) · 할일=있음|없음
--known : 아직 못 고친 것 — 틀려도 실패로 치지 않고 알려만 준다(고쳐지면 '이제 맞음'으로 나오니 --known 을 떼고 다시 add).
시험(`test_reply_cases.py`)도 이 파일이 있으면 함께 돌린다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import atomic_file
import config_path
import data_paths

SKILL = "util-chrome-profiles"
FILE_NAME = "reply-cases.jsonl"
WANT_KEYS = {"상태": ("끝남", "내 답 필요"), "새일": ("예", "아니오"),
             "맺음": ("finished", "asking", "midway", "없음"), "할일": ("있음", "없음")}


def cases_path() -> Path:
    """시험은 자료 폴더를 임시로 바꾸므로 conftest 가 진짜 자리를 REPLY_CASES_FILE 로 넘긴다."""
    fixed = os.environ.get("REPLY_CASES_FILE")
    if fixed:
        return Path(fixed)
    return config_path.shared_data_dir(data_paths.data_dir(SKILL, create=False)) / FILE_NAME


def load(path: Path | None = None) -> list[dict]:
    path = path or cases_path()
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def case_id(case: dict) -> str:
    """같은 답이면 같은 번호 — 다시 add 하면 덮어쓴다."""
    body = " ".join(str(case.get("text") or "").split()) + "|" + " ".join(str(case.get("mine") or "").split())
    return hashlib.sha1(body.encode("utf-8")).hexdigest()[:10]


def save_case(case: dict, path: Path | None = None) -> str:
    path = path or cases_path()
    case = {**case, "id": case_id(case)}
    rows = [c for c in load(path) if c.get("id") != case["id"]] + [case]
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_file.write_text(path, "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in rows))
    return case["id"]


def parse_want(items: list[str]) -> dict[str, str]:
    want = {}
    for item in items:
        key, _, value = item.partition("=")
        key, value = key.strip(), value.strip()
        if key not in WANT_KEYS or value.removeprefix("!") not in WANT_KEYS[key]:
            raise ValueError(f"--want 는 {' / '.join(k + '=' + '|'.join(v) for k, v in WANT_KEYS.items())} 가운데: {item!r}")
        want[key] = value
    if not want:
        raise ValueError("--want 를 하나는 적어 주세요 (바르게 읽었으면 나와야 하는 값)")
    return want


def judge(case: dict) -> dict[str, str]:
    """매니저와 같은 함수로 지금 판정."""
    import chrome_profiles as cp
    text = str(case.get("text") or "")
    full = str(case.get("full") or "")
    messages = [{"who": "나", "text": str(case.get("mine") or "")}] if case.get("mine") else []
    messages.append({"who": "Claude", "text": text, **({"full": full} if full else {})})
    chat = {"streaming": False, "messages": messages}
    return {"상태": cp.reply_status(chat), "새일": "예" if cp.chat_ready(chat) else "아니오",
            "맺음": cp.reply_finish_state(text)[0] or "없음", "할일": "있음" if cp.reply_brief(full or text)[1] else "없음"}


def wrong(case: dict) -> dict[str, tuple[str, str]]:
    """{칸: (나와야 할 값, 지금 값)} — 맞으면 {}."""
    now = judge(case)
    out = {}
    for key, value in (case.get("want") or {}).items():
        ok = now[key] != value[1:] if value.startswith("!") else now[key] == value
        if not ok:
            out[key] = (value, now[key])
    return out


def check(cases: list[dict]) -> tuple[list[str], list[str]]:
    """(새로 틀린 것, 알려진 것 가운데 할 말) — 앞이 비어야 통과."""
    bad, notes = [], []
    for case in cases:
        miss = wrong(case)
        name = f"{case.get('id')} {case.get('name', '')} (ISSUE-{case.get('issue') or '?'} · {case.get('why', '')})"
        said = " · ".join(f"{k}: '{want}' 여야 하는데 '{now}'" for k, (want, now) in miss.items())
        if case.get("known"):
            notes.append(f"아직 못 고친 것 — {name}: {said}" if miss else f"이제 맞음(--known 떼기) — {name}")
        elif miss:
            tail = " ".join(str(case.get("full") or case.get("text") or "").split())[-120:]
            bad.append(f"{name}\n    {said}\n    답 끝: …{tail}")
    return bad, notes


def last_reply(messages: list[dict]) -> dict:
    """대화 글 목록 → {text, full, mine} (마지막 Claude 답과 그 앞의 내 글)."""
    for i in range(len(messages) - 1, -1, -1):
        m = messages[i]
        if m.get("who") == "Claude" and str(m.get("text") or "").strip():
            mine = next((str(x.get("text") or "") for x in reversed(messages[:i]) if x.get("who") == "나"), "")
            return {"text": str(m.get("text") or ""), "full": str(m.get("full") or ""), "mine": mine}
    return {}


def from_manager(who: str) -> dict:
    import dashboard
    info = dashboard.read_info()
    state = dashboard._call(info, "GET", "/api/state")
    for group in state.get("groups", []):
        for card in group.get("cards", []):
            if card.get("hwnd") and who in (card.get("name"), card.get("worker")):
                chat = dashboard._call(info, "GET", f"/api/chat?hwnd={int(card['hwnd'])}")
                return {"name": who, "shown": card.get("status") or "", **last_reply(chat.get("messages") or [])}
    return {}


def from_report(folder: str, who: str) -> dict:
    path = data_paths.data_dir(SKILL, "reports", create=False) / Path(folder).name / "replies.json"
    rows = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    return next((dict(r) for r in rows if r.get("name") == who), {})


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="잘못 읽은 진짜 답 모음(ISSUE-231)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    sub.add_parser("list")
    for name in ("show", "add"):
        p = sub.add_parser(name)
        p.add_argument("who", help="창 이름(예: 163)")
        p.add_argument("--report", default="", help="신고 묶음 폴더 이름")
        if name == "add":
            p.add_argument("--want", action="append", default=[])
            p.add_argument("--why", required=True, help="왜 그렇게 읽어야 하나 한 줄")
            p.add_argument("--issue", type=int, default=0)
            p.add_argument("--known", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd in ("check", "list"):
        cases = load()
        if a.cmd == "list":
            for c in cases:
                print(f"{c['id']} {c.get('name', '')} ISSUE-{c.get('issue') or '?'} {c.get('want')} {c.get('why', '')}{' [known]' if c.get('known') else ''}")
            return 0
        bad, notes = check(cases)
        print("\n".join(f"· {n}" for n in notes))
        print("\n".join(f"❌ {b}" for b in bad))
        print(f"진짜 답 {len(cases)}개 — 틀림 {len(bad)} · 아직 못 고친 것 {sum(1 for c in cases if c.get('known'))}  ({cases_path()})")
        return 1 if bad else 0
    reply = from_report(a.report, a.who) if a.report else from_manager(a.who)
    if not reply.get("text"):
        print(f"'{a.who}' 의 읽은 답이 없습니다" + (" — 신고 묶음에 replies.json 이 없거나 그 창이 없음" if a.report else ""))
        return 2
    if a.cmd == "show":
        print(f"나: …{reply.get('mine', '')[-200:]}\n답: {reply.get('full') or reply['text']}\n지금 판정: {judge(reply)}  (화면: {reply.get('shown', '')})")
        return 0
    try:
        want = parse_want(a.want)
    except ValueError as exc:
        print(exc)
        return 2
    case = {**reply, "want": want, "why": a.why, "issue": a.issue, "known": a.known, "at": datetime.now().strftime("%Y-%m-%d %H:%M")}
    print("담음", save_case(case), wrong(case) or "— 지금 판정은 이미 맞음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
