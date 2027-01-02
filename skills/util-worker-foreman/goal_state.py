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
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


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


def build_goal_state(note: str, branches: list[dict], prs: list[dict], logs: dict,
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
    pr_by_branch = {p.get("headRefName"): p for p in prs if p.get("headRefName")}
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
        who, note_text, next_step, resume_at = None, "", "", None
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
            if last.get("kind") == "PR 올림":
                state = "review"
            elif last.get("kind") == "막힘":
                state = "blocked"
            elif pr:
                state = "doing"
            elif why:
                state = "stopped"
            elif last.get("kind") in ("시작", "진행", "이어받음", "합칠 준비"):
                state = "doing"
            else:
                state, who = "unknown", "unknown"
                note_text = note_text or "가지에 이 일의 판정을 뒷받침할 일지 줄이 없음"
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
                      "who": who, "evidence": evidence, "next": next_step, "resume_at": resume_at, "note": note_text})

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
        st = "review" if last.get("kind") == "PR 올림" else "stopped" if verdict else "doing"
        s8_evidence = [{"kind": "branch", "ref": branch, "at": b.get("at")}]
        if pr:
            s8_evidence.insert(0, {"kind": "pr", "ref": f"#{pr.get('number')}", "at": pr.get("updatedAt")})
        items.append({"id": "S8", "name": branch.removeprefix("task/S8-"), "state": st,
                      "who": who, "evidence": s8_evidence,
                      "next": last.get("next") or "다음 내용 확인", "resume_at": None,
                      "note": why if who == "unknown" else ""})

    # 매니저는 소진·풀림 신호만 제공하며 카드 설명이나 일 텍스트를 매칭 키로 쓰지 않는다.
    for item in items:
        if item["state"] not in ("doing", "stopped") or item["who"] == "unknown":
            continue
        who_key = str(item["who"]).casefold()
        card = next((c for c in manager.get("cards", [])
                     if any((value := str(c.get(k) or "").casefold()) and
                            (value == who_key or who_key.endswith("-" + value) or value.endswith("-" + who_key))
                            for k in ("worker", "name", "key"))), None)
        if card and card.get("kind") == "stopped":
            reset = re.search(r"((?:내일 |\d\d/\d\d )?\d\d:\d\d)\s*풀림", str(card.get("kind_note") or ""))
            if reset:
                item["resume_at"] = reset.group(1)
                item["state"] = "stopped"
    done = sum(x["state"] == "done" for x in items)
    if read_errors:
        for item in items:
            if item["state"] == "free":
                item["state"] = "unknown"
                item["note"] = "; ".join(read_errors)
    idle = [x for x in items if x["state"] in ("free", "pc", "blocked", "unknown")]
    for item in idle:
        item["days_unclaimed"] = max(0, (now.date() - (_time((row_started or {}).get(item["id"])) or _time(note_updated) or now).date()).days)
    next_step = "사용량 남은 창에 묶음 이어서"
    if any(x["state"] == "stopped" for x in items):
        next_step += " — 소진된 해당 작업자만 --rescue"
    return {"name": name, "done": done, "total": len(rows), "at": now.isoformat(timespec="seconds"),
            "rows": items, "next_step": next_step, "errors": read_errors or [], "bad_rows": bad}
