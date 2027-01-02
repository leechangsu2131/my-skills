"""`foreman.py where` 를 진짜 git(임시 저장소)·가짜 깃허브·가짜 매니저로 끝까지 돌리는 시험(ISSUE-078, T316).

PR #343 의 첫 시험은 계산 함수에 손으로 만든 자료만 넣어서, 통과하고도 실제 출력이 틀렸다.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import foreman

TOOLS = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(TOOLS))
import claim_task  # noqa: E402
import pr_queue  # noqa: E402

NOW = datetime.now(timezone.utc)

TASKS = """# 할 일

| 번호 | 할 일 | 고칠 곳 | 상태 |
|---|---|---|---|
| T127 | **읽은 기록** — 설명 | x | R · 진행 |
| T303 | **영상 장면 캡처**: 설명 | x | R · 검토 |
| T304 | **주간 사용량**: 설명 | x | 완료(합침) |
| T305 | **영상 한 장 정리** 설명 | x | R · 교사 확인 대기 |
| T400 | **검토 기다리는 일** | x | R · 열림 |
| T401 | **고칠 것 달린 일** | x | R · 열림 |
| T402 | **합치면 되는 일** | x | R · 열림 |
| T403 | **지금 하는 일** | x | R · 열림 |
| T404 | **접은 일** | x | R · 열림 |
"""

NOTE = """# 데모

- 부르는 말: 데모
- 스킬: demo

| 번호 | 할 일 | 고칠 파일 | 먼저 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|---|
| T272 | **끝난 일** | a.py | | 시험 | R · 열림 |
| T279 | **아무도 안 잡은 일** | b.py | | 시험 | R · 열림 |
"""


def ago(**kw) -> str:
    return (NOW - timedelta(**kw)).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def g(cwd: Path, *args: str, when: str | None = None) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "시험", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "시험", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    if when:
        env.update(GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
    r = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def write(root: Path, name: str, text: str) -> None:
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(text, encoding="utf-8")


def work(seed: Path, branch: str, who: str, lines: list[str], when: str) -> str:
    g(seed, "checkout", "-q", "-b", branch, "main")
    write(seed, f"docs/worklog/{who}.md", "".join(f"- 2027-01-01 00:00 {x}\n" for x in lines))
    g(seed, "add", ".")
    g(seed, "commit", "-q", "-m", branch, when=when)
    sha = g(seed, "rev-parse", "HEAD")
    g(seed, "push", "-q", "origin", branch)
    g(seed, "checkout", "-q", "main")
    return sha


def merge(seed: Path, branch: str, subject: str) -> None:
    g(seed, "merge", "-q", "--no-ff", "-m", subject, branch, when=ago(days=1))


@pytest.fixture()
def repo(tmp_path, monkeypatch):
    origin, seed, clone = tmp_path / "origin.git", tmp_path / "seed", tmp_path / "clone"
    g(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    g(tmp_path, "clone", "-q", str(origin), str(seed))
    g(seed, "checkout", "-q", "-B", "main")
    write(seed, "docs/TASKS.md", TASKS)
    write(seed, "docs/bundles/demo.md", NOTE)
    g(seed, "add", ".")
    g(seed, "commit", "-q", "-m", "init", when=ago(days=5))
    # 쪽지를 오늘 고쳐도 '며칠째'는 그 줄이 생긴 날부터
    write(seed, "docs/bundles/demo.md", NOTE + "\n> 오늘 덧붙인 글\n")
    g(seed, "commit", "-q", "-am", "note edit", when=ago(minutes=5))
    g(seed, "push", "-q", "origin", "main")

    shas = {}
    shas["old"] = work(seed, "task/S8-demo-old", "codex", ["S8 (demo) 시작", "S8 (demo) PR 올림 — 올림"], ago(days=30))
    work(seed, "task/S8-demo-fix", "claude-web-173", ["S8 (demo) 진행 — 반 / 다음: 나머지"], ago(hours=5))
    work(seed, "task/T127-read", "claude-web-9", ["T127 진행 — 반 / 다음: 남은 것"], ago(hours=3))
    for n, branch in ((400, "task/T400-rv"), (401, "task/T401-fx"), (402, "task/T402-ok")):
        shas[n] = work(seed, branch, f"w{n}", [f"T{n} PR 올림 — 올림"], ago(hours=6))
    work(seed, "task/T403-live", "w403", ["T403 진행 — 하는 중"], ago(minutes=10))
    shas["closed"] = work(seed, "task/T404-no", "w404", ["T404 PR 올림 — 올림"], ago(days=3))
    work(seed, "fix/loose-end", "w500", ["고침 진행 — 반"], ago(days=2))
    # 합친 PR 뒤에 일지 한 줄만 더 올린 가지(T272 가 이랬음) · 커밋 번호는 다르지만 닫은 뒤 새 커밋이 없는 가지
    work(seed, "task/T405-after", "w405", ["T405 PR 올림 — 이미 합쳐짐"], ago(hours=20))
    work(seed, "task/T406-old", "w406", ["T406 PR 올림 — 올림"], ago(days=4))
    for branch, who, subject in (
            ("task/T272-end", "w272", "merge: task/T272-end (PR #1)"),
            ("task/T303-cap", "claude-web-178", "merge: task/T303-cap (PR #2)"),
            ("task/T304-week", "w304", "merge: task/T304-week (PR #3)"),
            ("task/T305-cards", "w305", "Merge pull request #4 from o/task/T305-cards")):
        work(seed, branch, who, [f"{branch.split('/')[1][:4]} PR 올림 — 올림"], ago(days=2))
        merge(seed, branch, subject)
    g(seed, "push", "-q", "origin", "main")
    g(tmp_path, "clone", "-q", str(origin), str(clone))

    open_prs = {400: ("task/T400-rv", []),
                401: ("task/T401-fx", ["[검토:b] 고칠 것 — 시험 빠짐"]),
                402: ("task/T402-ok", ["[검토:b] 통과"])}

    class FakeApi:
        fail = False

        def __init__(self, name):
            pass

        def list(self, path):
            if FakeApi.fail:
                raise pr_queue.ApiError("HTTP 403 시험")
            if path.startswith("pulls?state=open"):
                return [{"number": n, "author_association": "OWNER", "updated_at": ago(hours=6),
                         "head": {"ref": b, "sha": shas[n], "repo": {"full_name": "o/r"}}}
                        for n, (b, _) in open_prs.items()]
            if path.startswith("pulls?state=closed"):
                full = {"full_name": "o/r"}
                return [{"number": 99, "merged_at": None, "closed_at": ago(days=2),
                         "head": {"ref": "task/T404-no", "sha": shas["closed"], "repo": full}},
                        {"number": 98, "merged_at": ago(days=1), "closed_at": ago(days=1),
                         "head": {"ref": "task/T405-after", "sha": "0" * 40, "repo": full}},
                        {"number": 97, "merged_at": None, "closed_at": ago(days=3),
                         "head": {"ref": "task/T406-old", "sha": "1" * 40, "repo": full}}]
            n = int(path.split("/")[1])
            if path.endswith("/files"):
                return [{"filename": f"docs/worklog/w{n}.md", "additions": 1, "deletions": 0, "status": "modified", "patch": "@@ -0,0 +1 @@\n+- 일지 한 줄"}]
            # 댓글은 글만 주면 1시간 전, (글, 몇 분 전) 으로 주면 그때
            return [{"author_association": "OWNER", "body": body, "created_at": ago(minutes=minutes)}
                    for body, minutes in (c if isinstance(c, tuple) else (c, 60) for c in open_prs[n][1])]

        def get(self, path):
            if "check-runs" in path:
                return {"check_runs": [{"name": "c", "status": "completed", "conclusion": "success"}]}
            if path.startswith("commits/"):
                return {"commit": {"committer": {"date": ago(hours=6)}}}
            n = int(path.split("/")[1])
            full = {"full_name": "o/r"}
            return {"title": f"T{n} PR", "body": "", "draft": False, "mergeable": True, "author_association": "OWNER",
                    "head": {"ref": open_prs[n][0], "sha": shas[n], "repo": full}, "base": {"repo": full}}

    cards = []
    monkeypatch.setattr(pr_queue, "GhApi", FakeApi)
    monkeypatch.setattr(pr_queue, "detect_repo", lambda cwd=None: "o/r")
    monkeypatch.setattr(foreman, "call", lambda *a, **k: {"groups": [{"name": "g", "cards": cards}]})
    monkeypatch.setattr(foreman, "__file__", str(clone / "skills" / "util-worker-foreman" / "foreman.py"))
    monkeypatch.chdir(clone)
    for f in (claim_task.bundle_files, claim_task.remote_task_heads, claim_task.merged_numbers):
        f.cache_clear()
    yield {"clone": clone, "api": FakeApi, "cards": cards, "tmp": tmp_path,
           "comments": {n: c for n, (_, c) in open_prs.items()}}
    for f in (claim_task.bundle_files, claim_task.remote_task_heads, claim_task.merged_numbers):
        f.cache_clear()


def where(capsys, *args) -> str:
    foreman.cmd_where(list(args))
    return capsys.readouterr().out


def line(out: str, word: str) -> str:
    found = [x for x in out.splitlines() if word in x]
    assert found, f"{word!r} 줄이 없음:\n{out}"
    return found[0]


def section(out: str, head: str) -> str:
    body = out.split(head, 1)
    assert len(body) == 2, f"{head!r} 가 없음:\n{out}"
    rest = []
    for x in body[1].splitlines()[1:]:
        if not x.startswith("- "):
            break
        rest.append(x)
    return "\n".join(rest)


# ───────── 묶음 보기: 2026-12-30 에 실제 출력에서 틀렸던 것 ─────────

def test_stopped_s8_shows_in_first_line_not_zero(repo, capsys):
    first = where(capsys, "데모").splitlines()[0]
    assert "표 밖" in first and "멈춤 2" in first, first


def test_old_pr_note_without_open_pr_is_not_in_review(repo, capsys):
    row = line(where(capsys, "데모"), "demo-old")
    assert row.startswith("멈춤") and "열린 PR 없음" in row, row


def test_merged_row_is_not_in_progress(repo, capsys):
    out = where(capsys, "데모")
    assert "T272" not in out and "끝 1" in out.splitlines()[0]


def test_exhaustion_comes_from_manager_card_not_from_words(repo, capsys):
    assert "풀림" not in where(capsys, "데모")
    repo["cards"].append({"name": "173", "kind": "stopped", "kind_note": "10:00 풀림"})
    out = where(capsys, "데모")
    assert "10:00 풀림" in line(out, "demo-fix")
    assert "--rescue " in line(out, "다음 한마디") and "173" in line(out, "다음 한마디"), out


def test_days_are_counted_from_when_the_row_appeared(repo, capsys):
    assert "5일째" in line(where(capsys, "데모"), "T279")


def test_states_are_korean_and_next_word_names_bundle_and_worker(repo, capsys):
    out = where(capsys, "데모")
    for word in ("stopped", "doing", "free", "unknown", "review", "blocked"):
        assert word not in out.replace("claude-web", ""), out
    last = line(out, "다음 한마디")
    assert "「데모 묶음 이어서」" in last and "claude-web-173" in last, last


def test_works_from_another_folder(repo, capsys, monkeypatch):
    monkeypatch.chdir(repo["tmp"])
    assert "끝 1" in where(capsys, "데모").splitlines()[0]


# ───────── 부르는 말 없이: 마무리 안 된 것만 ─────────

def test_open_prs_are_split_by_what_is_left(repo, capsys):
    out = where(capsys)
    assert "w400 · T400 검토 기다리는 일 · PR #400" in section(out, "검토 없음")
    assert "w401 · T401 고칠 것 달린 일 · PR #401" in section(out, "고칠 것 달림")
    assert "w402 · T402 합치면 되는 일 · PR #402" in section(out, "합치기만 남음")
    assert all("→" in x for x in section(out, "검토 없음").splitlines())


def test_branches_without_pr_that_stopped(repo, capsys):
    part = section(where(capsys), "가지만 있고 PR 없이 멈춤")
    assert "claude-web-9 · T127 읽은 기록" in part and "「T127 이어받아」" in part
    assert "codex · S8 demo" in part and "claude-web-173 · S8 demo" in part and "w500 · fix/loose-end" in part
    assert "T403" not in part and "T404" not in part and "T272" not in part


def test_merged_but_tasks_not_done(repo, capsys):
    part = section(where(capsys), "합쳐졌는데 TASKS 가 완료 아님")
    assert "claude-web-178 · T303 영상 장면 캡처" in part
    assert "w305 · T305 영상 한 장 정리" in part and "선생님 확인" in line(part, "T305")
    assert "T304" not in part


def test_no_word_does_not_print_bundles(repo, capsys):
    assert "데모:" not in where(capsys)


def test_gh_failure_is_unknown_not_zero(repo, capsys):
    repo["api"].fail = True
    out = where(capsys)
    assert "열린 PR: 모름" in out and "HTTP 403" in out
    assert "검토 없음" not in out and "PR 없이 멈춤" not in out
    assert "PR 이 있는지 모름" in out and "T127" in out
    bundle = where(capsys, "데모")
    assert "모름" in line(bundle, "T279")


def test_manager_off_keeps_repository_answers(repo, capsys, monkeypatch):
    def off(*a, **k):
        raise foreman.ManagerOff("꺼짐")
    monkeypatch.setattr(foreman, "call", off)
    out = where(capsys, "데모")
    assert "아무도 안 잡음" in line(out, "T279") and "소진 시각: 모름" in out


def test_json_of_unfinished(repo, capsys):
    data = json.loads(where(capsys, "--json"))
    assert [x["pr"] for x in data["prs"]["review"]] == [400] and data["errors"] == []
    repo["api"].fail = True
    data = json.loads(where(capsys, "--json"))
    assert data["prs"] is None and data["errors"]


def test_worklog_only_after_merged_pr_and_closed_pr_are_not_stalled(repo, capsys):
    out = where(capsys)
    part = section(out, "가지만 있고 PR 없이 멈춤")
    assert "T405" not in part and "T406" not in part, part
    closed = line(out, "닫은 PR 의 가지")
    assert "task/T404-no" in closed and "task/T406-old" in closed and "T405" not in closed


def test_unfinished_statuses_and_unknown_worker_words():
    import unfinished
    now = datetime.now(timezone.utc)
    result = unfinished.build([], {}, {}, {}, [("T120", "w"), ("T89", "w")], {},
                              {"T120": "P · 열림", "T89": "프로젝트 P1 — 남음"}, "", None, now)
    assert all("총괄" in x["next"] for x in result["merged_not_done"])
    pr = pr_queue.Pr(number=7, title="t", branch="task/T9-x", draft=False, head_sha="a", body="", files=[],
                     authors=set(), mergeable=False, ci="success", ci_note="", head_time=now - timedelta(days=1),
                     reviews=[], claims=[], trusted=True, teacher_flag=False)
    item = unfinished.build([pr], {}, {}, {}, [], {}, {}, "", None, now)["prs"]["fix"][0]
    assert item["next"] == "아무 창에 「PR #7 고쳐 줘」", item


def test_running_ci_means_wait_not_fix():
    import unfinished
    now = datetime.now(timezone.utc)
    pr = pr_queue.Pr(number=8, title="t", branch="docs/x", draft=False, head_sha="a", body="", files=[],
                     authors={"w"}, mergeable=True, ci="pending", ci_note="26/26개 진행 중", head_time=now,
                     reviews=[pr_queue.Review("b", "통과", "", now, None)], claims=[], trusted=True, teacher_flag=False)
    item = unfinished.build([pr], {}, {}, {}, [], {}, {}, "", None, now)["prs"]["merge"][0]
    assert item["next"] == "검사가 끝나면 b 에게 「PR #8 합쳐 줘」", item


# ───────── 열린 PR 줄: 맡은 계정의 소진 · 검토 중 (총괄이 교사 PC 에서 본 것, 2027-01-02) ─────────

def spent(repo, name: str, at: str = "23:00") -> None:
    repo["cards"].append({"name": name, "kind": "stopped", "kind_note": f"{at} 풀림 · 작업 중 멈춤"})


def test_spent_writer_is_not_asked_to_fix(repo, capsys):
    spent(repo, "w401")
    row = line(where(capsys), "PR #401")
    assert "소진, 23:00 풀림" in row, row
    assert row.endswith("→ 아무 창에 「PR #401 이어받아 고쳐 줘」"), row


def test_spent_time_is_shown_on_every_open_pr_line(repo, capsys):
    spent(repo, "w400", "내일 10:00")
    row = line(where(capsys), "PR #400")
    assert "소진, 내일 10:00 풀림" in row and "다른 계정에 「PR #400 검토해 줘」" in row, row


def test_started_review_shows_and_says_wait(repo, capsys):
    for n in (400, 401):
        repo["comments"][n].append(("[검토중:claude-web-176] 검토를 시작했어요", 5))
    out = where(capsys)
    for ref in ("PR #400", "PR #401"):
        row = line(out, ref)
        assert "claude-web-176 검토 중" in row and row.endswith("→ 기다리기"), row


def test_review_mark_ends_with_verdict_or_after_half_hour(repo, capsys):
    repo["comments"][400].append(("[검토중:b] 검토를 시작했어요", 45))
    repo["comments"][401][:] = [("[검토중:b] 검토를 시작했어요", 20), ("[검토:b] 고칠 것 — 시험 빠짐", 5)]
    out = where(capsys)
    assert "검토 중" not in out, out
    assert "「PR #401 고쳐 줘」" in line(out, "PR #401")


def test_spent_reviewer_is_not_waited_for(repo, capsys):
    repo["comments"][400].append(("[검토중:claude-web-176] 검토를 시작했어요", 5))
    spent(repo, "176", "21:00")
    row = line(where(capsys), "PR #400")
    assert "claude-web-176 소진, 21:00 풀림" in row and "기다리기" not in row, row
    assert "다른 계정에 「PR #400 검토해 줘(검토중 표시는 --force 로)」" in row, row


def test_spent_approver_hands_merge_to_any_window(repo, capsys):
    spent(repo, "b")
    row = line(where(capsys), "PR #402")
    assert "b 소진, 23:00 풀림" in row and row.endswith("→ 아무 창에 「PR #402 이어받아 합쳐 줘」"), row


def test_spent_named_merger_is_waited_for():
    import unfinished
    now = datetime.now(timezone.utc)
    pr = pr_queue.Pr(number=8, title="t", branch="docs/x", draft=False, head_sha="a", body="합치기: claude-web-9",
                     files=[], authors={"w"}, mergeable=True, ci="success", ci_note="", head_time=now,
                     reviews=[pr_queue.Review("b", "통과", "", now, None)], claims=[], trusted=True, teacher_flag=False)
    manager = {"cards": [{"name": "9", "kind": "stopped", "kind_note": "23:00 풀림"}]}
    item = unfinished.build([pr], {}, {}, {}, [], {}, {}, "", manager, now)["prs"]["merge"][0]
    # '합치기: 이름' 은 도구가 다른 창의 합치기를 거절한다
    assert "claude-web-9 소진, 23:00 풀림" in item["note"], item
    assert item["next"] == "기다리기 — 합치기는 claude-web-9 몫(23:00 풀림)", item


@pytest.mark.parametrize("boss", ["", "합치기: w2"])
@pytest.mark.parametrize("stopped", [False, True])
def test_rule_file_pr_is_sent_to_teacher_pc_not_to_a_worker(boss, stopped):
    """규칙 파일을 바꾼 PR 은 작업자 누구도 못 합침 — 「걸린 것 풀고 합쳐」라고 하지 않는다(PR #393 검토)."""
    import unfinished
    now = datetime.now(timezone.utc)
    pr = pr_queue.Pr(
        number=393, title="t", branch="task/T316-x", draft=False, head_sha="abc1234", body=boss,
        files=[{"filename": "tools/claim_task.py", "status": "modified", "patch": "+x"}], authors={"w1"},
        mergeable=True, ci="success", ci_note="", head_time=now - timedelta(hours=1),
        reviews=[pr_queue.Review("w2", "통과", "ok", now, None)], claims=[], trusted=True, teacher_flag=False)
    manager = {"cards": [{"worker": "w2", "kind": "stopped", "kind_note": "23:00 풀림"}]} if stopped else {}
    item = unfinished.build([pr], {}, {}, {}, [], {}, {}, "", manager, now)["prs"]["merge"][0]
    assert item["next"] == "교사 PC(총괄)에 「PR #393 합쳐 줘」", item
    assert "교사 PC" in item["note"], item
