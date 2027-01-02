"""묶음 일의 상태를 저장소·작업자 일지·매니저 스냅샷에서 계산한다."""
from __future__ import annotations

import re
from datetime import datetime, timedelta


def _time(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    # 웹 작업자의 커밋은 +00:00 — 시간대를 떼기만 하면 9시간 어긋나 방금 올린 일이 '멈춤'이 됨
    return parsed.astimezone().replace(tzinfo=None) if parsed.tzinfo else parsed


def _row_id(branch):
    m = re.match(r"task/(T\d+)-", branch)
    return m.group(1) if m else "S8"


def _branch_task(branch, skills):
    m = re.fullmatch(r"task/S8-(.+)", branch)
    return bool(m and any(m.group(1) == s or m.group(1).startswith(s + "-") for s in skills))


def _who(branch, pr, log):
    """같은 가지의 해당 일지 줄에서 작업자를 읽는다. 커밋 작성자를 작업자로 단정하지 않는다."""
    logged = log.get("who") if log else None
    if logged:
        return logged, ""
    return "unknown", f"{branch}에 해당 일의 작업자 일지가 없음"


NO_PR = "「PR 올림」이라 적었는데 열린 PR 없음"


def exhausted_until(who: str | None, manager: dict) -> str | None:
    """매니저 카드가 그 작업자를 소진(stopped)으로 보일 때만 풀리는 시각. 일지·답의 말투로는 짐작하지 않는다."""
    key = str(who or "").casefold()
    if not key or key == "unknown":
        return None
    for card in manager.get("cards", []):
        values = [str(card.get(k) or "").casefold() for k in ("worker", "name", "key")]
        if any(v and (v == key or key.endswith("-" + v) or v.endswith("-" + key)) for v in values):
            if card.get("kind") != "stopped":
                return None
            reset = re.search(r"((?:내일 |\d\d/\d\d )?\d\d:\d\d)\s*풀림", str(card.get("kind_note") or ""))
            return reset.group(1) if reset else None
    return None


def _live_state(kind: str, pr, stale, prs_unknown: bool) -> tuple[str, str]:
    """살아 있는 가지 하나의 (상태, 덧말). 'PR 검토'는 열린 PR 이 실제로 있을 때만."""
    if kind == "막힘":
        return "blocked", ""
    if pr and (kind == "PR 올림" or stale):
        return "review", ""
    if kind == "PR 올림":
        return ("unknown", "열린 PR 을 못 읽음") if prs_unknown else ("stopped", NO_PR)
    if pr:
        return "doing", ""
    if stale:
        return "stopped", ""
    if kind in ("시작", "진행", "이어받음", "합칠 준비"):
        return "doing", ""
    return "unknown", "가지에 이 일의 판정을 뒷받침할 일지 줄이 없음"


def build_goal_state(note: str, branches: list[dict], prs: list[dict] | None, logs: dict,
                     manager: dict, now: datetime, merged: set[str] | None = None,
                     note_updated: datetime | None = None, read_errors: list[str] | None = None,
                     row_started: dict[str, datetime] | None = None) -> dict:
    """입력 스냅샷만으로 일별 상태 dict를 만든다. git·gh·매니저를 호출하지 않는다."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
    import claim_task as ct

    rows, bad = ct.bundle_rows(note)
    aliases = ct.bundle_field(note, "부르는 말")
    name = aliases[0] if aliases else "묶음"
    skills = set(ct.bundle_field(note, "스킬"))
    merged = merged or set()
    merged_ids = {value if re.fullmatch(r"T\d+", value) else _row_id(value)
                  for value in merged if value and (re.fullmatch(r"T\d+", value) or _row_id(value) != "S8")}
    prs_unknown = prs is None
    pr_by_branch = {p.get("headRefName"): p for p in prs or [] if p.get("headRefName")}
    items = []
    for row in rows:
        rid = row["no"]
        is_done = ct.row_done(row, merged_ids) or any(b.get("name") in merged and _row_id(b.get("name", "")) == rid for b in branches)
        evidence = []
        matches = []
        for b in branches:
            branch = b.get("name", "")
            if _row_id(branch) == rid:
                matches.append(b)
        live = []
        for b in matches:
            branch = b.get("name", "")
            pr = pr_by_branch.get(branch)
            if branch in merged:
                evidence.append({"kind": "merged", "ref": branch, "at": b.get("at")})
                continue
            live.append(b)
            if pr:
                evidence.append({"kind": "pr", "ref": f"#{pr.get('number')}", "at": pr.get("updatedAt")})
            evidence.append({"kind": "branch", "ref": branch, "at": b.get("at")})
        state = "done" if is_done else ("unknown" if read_errors else "free")
        who, note_text, next_step, resume_at, takeover = None, "", "", None, False
        if live and not is_done:
            b = sorted(live, key=lambda x: x.get("at") or "", reverse=True)[0]
            branch = b["name"]
            pr = pr_by_branch.get(branch)
            log = logs.get(branch)
            raw_log = log or {}
            lines = raw_log.get("lines") or []
            referenced_lines = [x for x in lines if re.search(r"\bT\d+\b", str(x.get("text", "")))]
            task_lines = [x for x in referenced_lines if rid in re.findall(r"\bT\d+\b", str(x.get("text", "")))] if rid.startswith("T") else lines
            if not referenced_lines:
                task_lines = lines
            last = task_lines[-1] if task_lines else {}
            who, who_note = _who(branch, pr, {**raw_log, "who": (last.get("who") if task_lines else None)})
            note_text = who_note
            if not lines:
                items.append({"id": rid, "name": re.sub(r"[*`]", "", row["what"]).split(" — ")[0], "state": "unknown",
                              "who": "unknown", "evidence": evidence, "next": "다음 내용 확인", "resume_at": None,
                              "note": f"{branch}의 작업자 일지를 못 읽음"})
                continue
            referenced = set(re.findall(r"\bT\d+\b", str((referenced_lines[-1] if referenced_lines else {}).get("text", ""))))
            if rid.startswith("T") and referenced and not task_lines:
                state, who = "unknown", "unknown"
                note_text = f"{branch} 일지에는 {', '.join(sorted(referenced))} 줄만 있음"
                items.append({"id": rid, "name": re.sub(r"[*`]", "", row["what"]).split(" — ")[0], "state": state,
                              "who": who, "evidence": evidence, "next": "다음 내용 확인", "resume_at": None, "note": note_text})
                continue
            branch_state = {"branch": "origin/" + branch, "hours": (now - (_time(b.get("at")) or now)).total_seconds() / 3600,
                            "kind": last.get("kind", ""), "who": who if who != "unknown" else "", "elsewhere": False}
            why = ct.takeover_reason(branch_state)
            state, extra = _live_state(last.get("kind", ""), pr, why, prs_unknown)
            takeover = state == "stopped" and bool(why)
            if state == "unknown":
                who = "unknown"
            note_text = extra or note_text
            next_step = last.get("next") or "다음 내용 확인"
            evidence.append({"kind": "worklog", "ref": branch, "at": last.get("at")})
            if who_note:
                note_text = who_note
        if state == "free" and row["after"]:
            unfinished = [n for n in row["after"] if any(r["no"] == n and not ct.row_done(r, merged_ids) for r in rows)]
            if unfinished:
                state, note_text = "blocked", "먼저 끝나야 함: " + ", ".join(unfinished)
        if state == "free" and re.match(r"\s*P\s*·", row["status"]):
            state = "pc"
        items.append({"id": rid, "name": re.sub(r"[*`]", "", row["what"]).split(" — ")[0], "state": state,
                      "who": who, "evidence": evidence, "next": next_step, "resume_at": resume_at, "note": note_text,
                      "takeover": takeover})

    # 묶음 표에 없는, 지정 스킬의 살아 있는 S8 가지도 별도 줄로 드러낸다.
    known = {r["id"] for r in items}
    for b in branches:
        branch = b.get("name", "")
        if not _branch_task(branch, skills) or branch in merged:
            continue
        log = logs.get(branch) or {}
        pr = pr_by_branch.get(branch)
        who, why = _who(branch, pr, log)
        lines = log.get("lines") or []
        last = lines[-1] if lines else {}
        verdict = ct.takeover_reason({"branch": "origin/" + branch,
                                      "hours": (now - (_time(b.get("at")) or now)).total_seconds()/3600,
                                      "kind": last.get("kind", ""), "who": who, "elsewhere": False})
        st, extra = _live_state(last.get("kind", ""), pr, verdict, prs_unknown)
        s8_evidence = [{"kind": "branch", "ref": branch, "at": b.get("at")}]
        if pr:
            s8_evidence.insert(0, {"kind": "pr", "ref": f"#{pr.get('number')}", "at": pr.get("updatedAt")})
        items.append({"id": "S8", "name": branch.removeprefix("task/S8-"), "state": st,
                      "who": who, "evidence": s8_evidence,
                      "next": last.get("next") or "다음 내용 확인", "resume_at": None,
                      "note": extra or (why if who == "unknown" else ""), "takeover": st == "stopped" and bool(verdict)})

    # 매니저는 소진·풀림 신호만 제공하며 카드 설명이나 일 텍스트를 매칭 키로 쓰지 않는다.
    for item in items:
        if item["state"] not in ("doing", "stopped") or item["who"] == "unknown":
            continue
        resume = exhausted_until(item["who"], manager)
        if resume:
            item["resume_at"], item["state"] = resume, "stopped"
            item["takeover"] = True
    done = sum(x["state"] == "done" for x in items)
    if read_errors:
        for item in items:
            if item["state"] == "free":
                item["state"] = "unknown"
                item["note"] = "깃허브·저장소를 다 못 읽음"
    idle = [x for x in items if x["state"] in ("free", "pc", "blocked", "unknown")]
    for item in idle:
        item["days_unclaimed"] = max(0, (now.date() - (_time((row_started or {}).get(item["id"])) or _time(note_updated) or now).date()).days)
    next_step = _next_word(name, items, bool(read_errors))
    return {"name": name, "done": done, "total": len(rows), "at": now.isoformat(timespec="seconds"),
            "rows": items, "next_step": next_step, "errors": read_errors or [], "bad_rows": bad}


def _next_word(name: str, items: list[dict], errors: bool) -> str:
    """선생님이 그대로 옮길 한마디 — 묶음 이름과, 이어받는 것이면 누구의 무엇인지."""
    say = f"「{name} 묶음 이어서」"
    if items and all(x["state"] == "done" for x in items):
        return f"{name} 묶음은 모두 끝 — 마지막 결과만 확인"
    stuck = [x for x in items if x.get("takeover")]
    if stuck:
        whose = ", ".join(f"{x['who']} 의 {x['id'] if x['id'] != 'S8' else x['name']}" for x in stuck[:3])
        out = f"사용량 남은 창에 {say} — 이어받을 것: {whose}" + (f" 외 {len(stuck) - 3}" if len(stuck) > 3 else "")
        spent = list(dict.fromkeys(x["who"] for x in stuck if x.get("resume_at")))
        if spent:
            out += f" (소진: 명령 끝에 {' · '.join('--rescue ' + w for w in spent)}" + (" — 창마다 하나씩)" if len(spent) > 1 else ")")
        return out
    if errors:
        return "아래 '읽기 실패'를 먼저 확인 — 지금은 모름"
    if any(x["state"] == "free" for x in items):
        return f"사용량 남은 창에 {say}"
    if any(x["state"] == "review" for x in items):
        return f"쓴 사람이 아닌 창에 {say} (검토·합치기)"
    if any(x["state"] == "doing" for x in items):
        return "하는 중 — 기다리기"
    if any(x["state"] == "pc" for x in items):
        return f"교사 PC 작업자에게 {say} (교사 PC 몫만 남음)"
    return f"총괄이 막힌 까닭을 보기 ({name} 묶음)"


STATE_WORDS = {"doing": "하는 중", "stopped": "멈춤", "review": "PR 검토·합치기 기다림", "blocked": "막힘",
               "free": "아무도 안 잡음", "pc": "교사 PC 몫", "unknown": "모름", "done": "끝"}


def render(result: dict) -> str:
    """build_goal_state 결과를 선생님이 읽는 글로."""
    live = ("doing", "stopped", "review")
    table = [r for r in result["rows"] if r["id"].startswith("T")]
    active = sum(r["state"] in live for r in table)
    first = (f"{result['name']}: {result['total']}개 중 끝 {result['done']} · 진행 중 {active}"
             f" · 남음 {result['total'] - result['done'] - active}")
    outside = [r for r in result["rows"] if r["id"] == "S8"]
    if outside:
        counts = " · ".join(f"{STATE_WORDS[s]} {n}" for s in ("stopped", "doing", "review", "blocked", "unknown")
                            if (n := sum(r["state"] == s for r in outside)))
        first += f" · 표 밖 S8 {len(outside)}개({counts})"
    lines = [first]
    for row in result["rows"]:
        if row["state"] == "done":
            continue
        word = STATE_WORDS[row["state"]]
        note = f" · {row['note']}" if row.get("note") else ""
        if row["id"] == "S8" or row["state"] in live:
            who = "누구인지 모름" if row["who"] in (None, "unknown") else row["who"]
            resume = f" · 소진, {row['resume_at']} 풀림" if row.get("resume_at") else ""
            pr = next((f" · PR {e['ref']}" for e in row["evidence"] if e["kind"] == "pr"), "")
            lines.append(f"{word}: {row['name']} ({row['id']}) — {who}{resume}{pr}{note}")
        else:
            age = f" · {row['days_unclaimed']}일째" if row.get("days_unclaimed") else ""
            lines.append(f"남음: {row['name']} ({row['id']}) — {word}{note}{age}")
    if result.get("manager_error"):
        lines.append(f"소진 시각: 모름 — {result['manager_error']}")
    lines += [f"읽기 실패 — 모름: {e}" for e in result["errors"]]
    lines.append("다음 한마디: " + result["next_step"])
    return "\n".join(lines)
