"""부르는 말 없는 `foreman.py where` — 마무리 안 된 것만(ISSUE-078, T316).

`build` 는 읽어 온 자료만으로 판정하고, `collect` 는 git·깃허브를 읽는다(아무것도 바꾸지 않음, fetch 만).
못 읽은 것은 빈 목록이 아니라 None(=모름)으로 남긴다.
"""
from __future__ import annotations

import re
import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import claim_task as ct  # noqa: E402
import pr_queue  # noqa: E402

from goal_state import exhausted_until  # noqa: E402

UNKNOWN_WHO = "누구인지 모름"
PR_GROUPS = (("review", "검토 없음"), ("fix", "고칠 것 달림"), ("merge", "합치기만 남음"), ("teacher", "선생님 결정 대기"))


def task_titles(texts: list[str]) -> dict[str, str]:
    """`| T316 | **이름** — 설명 |` 줄에서 번호 → 짧은 이름. 앞에 준 글이 이긴다."""
    out: dict[str, str] = {}
    for text in texts:
        for number, cell in re.findall(r"^\|\s*(T\d+)\s*\|\s*([^|\n]+)", text, re.M):
            bold = re.search(r"\*\*(.+?)\*\*", cell)
            name = bold.group(1) if bold else re.split(r" — |: ", cell)[0]
            out.setdefault(number, re.sub(r"[*`]", "", name).strip()[:40])
    return out


def task_statuses(tasks: str) -> dict[str, str]:
    return dict(re.findall(r"^\|\s*(T\d+)\s*\|.*\|\s*([^|\n]*?)\s*\|\s*$", tasks, re.M))


def branch_id(branch: str) -> str | None:
    """task/T12-x → T12 · task/S8-demo → 'S8 demo' · 그 밖은 None."""
    m = re.match(r"task/(T\d+)-", branch)
    if m:
        return m.group(1)
    return "S8 " + branch[len("task/S8-"):] if branch.startswith("task/S8-") else None


def what(branch: str, titles: dict, fallback: str = "") -> str:
    ident = branch_id(branch)
    if ident and ident.startswith("T"):
        return f"{ident} {titles.get(ident, '')}".strip()
    return ident or fallback or branch


def holder(lines: list[tuple[str, str]], authors=()) -> str:
    """그 가지를 마지막으로 잡은(시작·이어받음) 사람 → 마지막 일지 쓴 사람 → PR 작성자. 없으면 모름."""
    claims = [w for w, x in lines if ct.log_kind(x) in ("시작", "이어받음")]
    if claims:
        return claims[-1]
    if lines:
        return lines[-1][0]
    return ", ".join(sorted(authors)) or UNKNOWN_WHO


def _age(hours: float) -> str:
    return f"{hours:.0f}시간" if hours < 48 else f"{hours / 24:.0f}일"


def reviewing(pr, now: datetime) -> str | None:
    """지금 검토 중인 사람. '검토중' 표시 뒤에 그 사람의 판정이 올라왔으면 끝난 검토라 뺀다."""
    open_claims = [(who, when) for who, when in pr.claims
                   if not any(r.time >= when and pr_queue.same_name(r.reviewer, who) for r in pr.reviews)]
    return pr_queue.review_claimed_by(replace(pr, claims=open_claims), None, now)


def _pr_item(pr, logs: dict, titles: dict, tasks: str, manager: dict, now: datetime) -> tuple[str, dict]:
    who = holder(logs.get(pr.branch, []), pr.authors)
    state, info = pr_queue.review_state(pr)
    problems = [] if state != "changes" else [info]
    if pr.mergeable is False:
        problems.append("main 과 충돌")
    if pr.ci == "failure":
        problems.append(f"CI 실패({pr.ci_note})")
    ref = f"PR #{pr.number}"
    note = ""
    resume = exhausted_until(who, manager)
    claimed = reviewing(pr, now)
    claimed_resume = exhausted_until(claimed, manager)
    extra = []  # 덧말 뒤에 붙일 검토 중·소진 표시
    if state == "teacher":
        group, nxt = "teacher", f"선생님이 {ref} 를 보고 정하기"
    elif problems or pr.draft:
        group = "fix"
        note = "; ".join(problems) or "초안"
        known = who != UNKNOWN_WHO
        verb = "고쳐" if problems else "마저 해"
        if resume:
            nxt = f"아무 창에 「{ref} 이어받아 {verb} 줘」"
        else:
            nxt = (f"{who} 에게 " if known else "아무 창에 ") + f"「{ref} {verb} 줘」"
            last = max([pr.head_time] + [r.time for r in pr.reviews])
            ident = branch_id(pr.branch)
            if known and problems and ident and now - last >= timedelta(hours=ct.STALE_HOURS):
                nxt += f" (그 창이 안 되면 아무 창에 「{ident} 이어받아」)"
    elif state == "approved" or (pr_queue.easy_claimed(pr) and not pr_queue.easy_blockers(pr)):
        group = "merge"
        boss = pr_queue.named_merger(pr)
        # '합치기: 이름' 은 맡길 사람으로 이미 적으므로, 그 사람 눈으로 본 남은 걸림만 보여 준다
        approver = next((r.reviewer for r in pr_queue.approvals(pr)), None)
        merger = boss or approver or who
        left = pr_queue.merge_blockers(pr, boss or approver, tasks, now)
        note = "; ".join(left[:2]) or ("쉬운 일" if state != "approved" else f"검토 통과 {info}")
        merger_resume = exhausted_until(merger, manager)
        waiting_ci = bool(left) and all(x.startswith(("CI 진행 중", "CI 결과가 아직", "GitHub 가 아직")) for x in left)
        if merger_resume and merger != who:
            extra.append(f"{merger} 소진, {merger_resume} 풀림")
        if any("교사 PC" in x for x in left):   # 작업자는 못 푸는 걸림(규칙 파일·P) — 누구에게 시켜도 거절됨
            note = next(x for x in left if "교사 PC" in x)
            nxt = f"교사 PC(총괄)에 「{ref} 합쳐 줘」"
        elif merger_resume and boss:   # '합치기: 이름' 은 도구가 다른 창의 합치기를 거절함
            nxt = f"기다리기 — 합치기는 {boss} 몫({merger_resume} 풀림)"
        elif merger_resume and state != "approved":   # 검토 없는 쉬운 일은 쓴 사람만 합침
            nxt = f"다른 계정에 「{ref} 검토해 줘」"
        else:
            say = (f"아무 창에 「{ref} 이어받아 {'' if not left or waiting_ci else '걸린 것 풀고 '}합쳐 줘」"
                   if merger_resume else f"{merger} 에게 「{ref} 합쳐 줘」")
            if not left:
                nxt = say
            elif waiting_ci:
                nxt = f"검사가 끝나면 {say}"
            else:
                nxt = say if merger_resume else f"{merger} 가 걸린 것을 풀고 합치기"
    else:
        group = "review"
        note = "" if info == "검토 없음" else info
        nxt = f"다른 계정에 「{ref} 검토해 줘」"
    if claimed and claimed_resume:   # 검토하다 소진된 창은 기다리지 않음
        extra.insert(0, f"{claimed} 검토 중 표시")
        if claimed != who:
            extra.append(f"{claimed} 소진, {claimed_resume} 풀림")
        if group == "review":   # 표시가 30분 안이면 pr_queue --review 가 거절하므로 --force 까지 말함
            nxt = f"다른 계정에 「{ref} 검토해 줘(검토중 표시는 --force 로)」"
    elif claimed:
        extra.insert(0, f"{claimed} 검토 중")
        if group != "teacher":
            nxt = "기다리기"
    if resume:
        extra.append(f"소진, {resume} 풀림")
    note = " · ".join(x for x in (note, *extra) if x)
    return group, {"who": who, "what": what(pr.branch, titles, pr.title), "pr": pr.number, "note": note, "next": nxt}


def build(prs: list | None, branches: dict | None, logs: dict, closed: dict | None, merged_rows: list | None,
          titles: dict, statuses: dict, tasks: str, manager: dict | None, now: datetime) -> dict:
    """prs: pr_queue.Pr 목록 · branches: {이름: {sha, time, hours, merged, after}} · logs: {이름: [(작업자, 줄)]}
    closed: {닫힌 PR 가지: [{sha, at(unix), merged}]} · merged_rows: [(번호, 작업자)] · None 은 '못 읽음'."""
    result = {"at": now.isoformat(timespec="seconds"), "prs": None, "stalled": [], "pr_unknown": prs is None,
              "merged_not_done": None, "skipped": {"working": 0, "closed": [], "done_left": []}, "errors": []}
    if prs is not None:
        result["prs"] = {key: [] for key, _ in PR_GROUPS}
        for pr in sorted(prs, key=lambda p: p.number):
            group, item = _pr_item(pr, logs, titles, tasks, manager or {}, now)
            result["prs"][group].append(item)

    open_heads = {p.branch for p in prs or []}
    if branches is None:
        result["stalled"], branches = None, {}
    for name, info in sorted(branches.items(), key=lambda kv: kv[1]["hours"]):
        if info["merged"] or name in open_heads or not name.startswith(pr_queue.PEER_BRANCHES):
            continue
        lines = logs.get(name, [])
        kind = ct.log_kind(lines[-1][1]) if lines else ""
        last_pr = max((closed or {}).get(name, []), key=lambda c: c["at"], default=None)
        if last_pr:
            # 2027-01-01 에 기록을 새로 써 커밋 번호가 달라진 가지가 있어 닫은 시각도 함께 본다
            if info["sha"] == last_pr["sha"] or info["time"] <= last_pr["at"]:
                if not last_pr["merged"]:
                    result["skipped"]["closed"].append(name)
                continue
            if (last_pr["merged"] and kind not in ("막힘", "그만둠")
                    and all(f.startswith("docs/worklog/") for f in info.get("after", []))):
                continue
        ident = branch_id(name)
        if ident and "완료" in statuses.get(ident, ""):
            result["skipped"]["done_left"].append(name)
            continue
        if kind not in ("그만둠", "막힘") and info["hours"] < ct.STALE_HOURS:
            result["skipped"]["working"] += 1
            continue
        who = holder(lines)
        note = f"{_age(info['hours'])} 멈춤"
        if kind == "막힘":
            note, nxt = f"막힘 · {_age(info['hours'])}", "총괄이 일지의 막힌 까닭을 풀기"
        elif kind == "PR 올림":
            note += " · 「PR 올림」이라 적었는데 " + ("PR 은 모름" if prs is None else "열린 PR 없음")
            nxt = f"{who} 에게 「{name} PR 열어 줘」(버릴 것이면 그렇다고)"
        elif ident:
            if kind == "그만둠":
                note = f"그만둠 · {_age(info['hours'])}"
            nxt = f"아무 창에 「{ident} 이어받아」"
        else:
            nxt = f"{who} 에게 「{name} 마저 하고 PR 열어 줘」"
        resume = exhausted_until(who, manager or {})
        if resume:
            note += f" · 소진, {resume} 풀림"
        result["stalled"].append({"who": who, "what": what(name, titles), "branch": name, "note": note, "next": nxt})

    if merged_rows is not None:
        result["merged_not_done"] = []
        for number, who in merged_rows:
            status = statuses.get(number)
            if status is None or "완료" in status:
                continue
            more = [n for n, i in branches.items() if not i["merged"] and branch_id(n) == number]
            if more:
                nxt = "같은 번호의 가지가 더 있음 — 그것을 마저 하기"
            elif re.search(r"교사|선생님", status):
                nxt = "선생님 확인이 끝나면 TASKS 를 완료로"
            elif re.search(r"열림|진행|보류|상시|프로젝트|대기", status):
                nxt = "총괄이 남은 몫이 있는지 보고 완료로"
            else:
                nxt = f"아무 창에 「{number} TASKS 완료로 바꿔」([쉬운 일] PR)"
            result["merged_not_done"].append({"who": who or UNKNOWN_WHO,
                                              "what": f"{number} {titles.get(number, '')}".strip(),
                                              "note": f"TASKS 는 「{status[:30]}」", "next": nxt})
    return result


def render(result: dict) -> str:
    def row(x):
        ref = f" · PR #{x['pr']}" if x.get("pr") else ""
        note = f" · {x['note']}" if x.get("note") else ""
        return f"- {x['who']} · {x['what']}{ref}{note} → {x['next']}"

    out = [f"마무리 안 된 것 ({result['at'][5:16].replace('T', ' ')} 읽음)", ""]
    if result["prs"] is None:
        out.append("① 열린 PR: 모름 — 깃허브를 못 읽음")
    else:
        total = sum(len(v) for v in result["prs"].values())
        out.append("① 열린 PR" + ("" if total else ": 없음"))
        for key, label in PR_GROUPS:
            if result["prs"][key]:
                out += [f"[{label} {len(result['prs'][key])}]", *map(row, result["prs"][key])]
    head = "② 멈춘 가지 — PR 이 있는지 모름" if result["pr_unknown"] else "② 가지만 있고 PR 없이 멈춤"
    stalled = result["stalled"]
    if stalled is None:
        out += ["", "② 멈춘 가지: 모름 — 저장소를 못 읽음"]
    else:
        out += ["", head + (f" {len(stalled)}" if stalled else ": 없음"), *map(row, stalled)]
    done = result["merged_not_done"]
    out.append("")
    if done is None:
        out.append("③ 합쳐졌는데 TASKS 가 완료 아님: 모름")
    else:
        out += ["③ 합쳐졌는데 TASKS 가 완료 아님" + (f" {len(done)}" if done else ": 없음"), *map(row, done)]
    skip = result["skipped"]
    extra = []
    if skip["working"]:
        extra.append(f"{ct.STALE_HOURS:g}시간 안에 올린(하는 중) 가지 {skip['working']}")
    if skip["closed"]:
        extra.append(f"닫은 PR 의 가지 {len(skip['closed'])}({', '.join(skip['closed'])})")
    if skip["done_left"]:
        extra.append(f"TASKS 완료인 일의 남은 가지 {len(skip['done_left'])}")
    if extra:
        out += ["", "뺀 것: " + " · ".join(extra)]
    out += [f"읽기 실패 — 모름: {e}" for e in result["errors"]]
    return "\n".join(out)


def _merged_rows(statuses: dict) -> list[tuple[str, str]]:
    """main 에 합쳐진 T 번호 가운데 TASKS 가 완료가 아닌 것과, 합친 가지가 남긴 일지의 작업자."""
    found: dict[str, set[str]] = {}
    log = ct.git("log", "origin/main", "--merges", "--since=120.days.ago", "--format=%H|%s")
    for entry in log.splitlines():
        commit, _, subject = entry.partition("|")
        for number in re.findall(r"\btask/(T\d{1,3})-", subject):
            if number not in statuses or "완료" in statuses[number]:
                continue
            names = ct.git("log", "--no-merges", "--format=", "--name-only", f"{commit}^1..{commit}^2",
                           "--", "docs/worklog", check=False)
            found.setdefault(number, set()).update(
                n for n in re.findall(r"docs/worklog/(.+)\.md", names) if n not in pr_queue.NOT_WORKERS)
    return sorted(((n, ", ".join(sorted(w))) for n, w in found.items()), key=lambda x: int(x[0][1:]))


def collect(prs: list | None, closed: dict | None, manager: dict | None, errors: list[str]) -> dict:
    """저장소를 읽어 build 에 넘긴다. 지금 폴더가 저장소여야 하고, 원격은 먼저 받아 온 상태여야 한다."""
    now = datetime.now(timezone.utc)
    branches, logs, merged_rows, titles, statuses, tasks = {}, {}, None, {}, {}, ""
    try:
        if ct.is_shallow():
            raise ct.GitError("얕은 복제본이라 합친 기록을 못 봄(git fetch --unshallow origin)")
        merged = set(ct.git("branch", "-r", "--merged", "origin/main", "--format=%(refname)").splitlines())
        refs = ct.git("for-each-ref", "--format=%(refname)|%(objectname)|%(committerdate:unix)", "refs/remotes/origin/")
        for entry in refs.splitlines():
            ref, sha, stamp = entry.split("|")
            name = ref[len("refs/remotes/origin/"):]
            if name in ("HEAD", "main"):
                continue
            branches[name] = {"sha": sha, "time": int(stamp), "hours": (now.timestamp() - int(stamp)) / 3600,
                              "merged": ref in merged}
            if ref not in merged and name.startswith(pr_queue.PEER_BRANCHES):
                logs[name] = ct.worklog_lines("origin/" + name)
                ends = [c["at"] for c in (closed or {}).get(name, []) if c["merged"]]
                if ends:  # 합친 PR 뒤에 무엇을 더 올렸나
                    branches[name]["after"] = ct.git(
                        "log", "--no-merges", "--format=", "--name-only", f"--since=@{int(max(ends))}",
                        f"origin/main..origin/{name}").split()
        tasks = ct.main_tasks_text()
        statuses = task_statuses(tasks)
        titles = task_titles([tasks, *ct.bundle_files().values()])
        merged_rows = _merged_rows(statuses)
    except (ct.GitError, OSError) as exc:
        errors.append(f"git: {exc}")
        branches = None
    result = build(prs, branches, logs, closed, merged_rows, titles, statuses, tasks, manager,
                   datetime.now().astimezone())
    result["errors"] = errors
    return result
