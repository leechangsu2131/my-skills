"""tools/claim_task.py 시험 — 임시 폴더에 가짜 원격 저장소와 작업 폴더를 만들어 git 으로 실제로 돌린다(네트워크 없음)."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "tools" / "claim_task.py"

TASKS = """# 할 일

> 고르는 순서(claim_task.py --next): K I

## K. 큰 일

| 번호 | 할 일 | 상태 |
|---|---|---|
| T98 | 큰 일 | R · 열림 |
| T99 | 교사 PC 일 | P · 열림 |

## B. 순서 밖

| 번호 | 할 일 | 상태 |
|---|---|---|
| T80 | 순서 밖 | 열림 |

## I. 다음 일

| 번호 | 할 일 | 상태 |
|---|---|---|
| T77 | 잠금 | 열림 |
| T78 | 검사 | 완료(2026-11-26 합침) |
| T79 | 진도 | 교사 결정 대기 |
| T31 | 한국어로 | 열림 |
| T54 | 기록 문장 | 보류(묶음 밖) |
| T70 | 교실 도구 | 프로젝트 P1(ag-1) |
"""

ENV = {**os.environ, "GIT_AUTHOR_NAME": "시험", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "시험", "GIT_COMMITTER_EMAIL": "t@example.invalid", "PYTHONIOENCODING": "utf-8"}


def run(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(list(args), cwd=cwd, env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace")


def g(cwd: Path, *args: str) -> str:
    r = run(cwd, "git", *args)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def claim(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return run(cwd, sys.executable, str(TOOL), *args)


@pytest.fixture()
def repos(tmp_path):
    """origin(빈 저장소) + 작업자 A·B 의 따로 받은 저장소 + A 의 같은 PC 작업 폴더(worktree)."""
    origin = tmp_path / "origin.git"
    g(tmp_path, "init", "--bare", "-b", "main", str(origin))
    seed = tmp_path / "seed"
    g(tmp_path, "clone", "-q", str(origin), str(seed))
    (seed / "docs" / "worklog").mkdir(parents=True)
    (seed / "docs" / "TASKS.md").write_text(TASKS, encoding="utf-8")
    (seed / "docs" / "worklog" / "README.md").write_text("# 일지\n", encoding="utf-8")
    g(seed, "add", ".")
    g(seed, "commit", "-q", "-m", "init")
    g(seed, "push", "-q", "origin", "HEAD:main")
    a, b = tmp_path / "a", tmp_path / "b"
    g(tmp_path, "clone", "-q", str(origin), str(a))
    g(tmp_path, "clone", "-q", str(origin), str(b))
    a2 = tmp_path / "a2"
    g(a, "worktree", "add", "-q", "--detach", str(a2), "origin/main")
    return {"origin": origin, "a": a, "b": b, "a2": a2}


def test_empty_task_check_is_free_and_changes_nothing(repos):
    r = claim(repos["a"], "T77", "--check")
    assert r.returncode == 0, r.stdout
    assert "비어 있어요" in r.stdout
    assert g(repos["a"], "ls-remote", "--heads", "origin") .count("task/") == 0


def test_claim_pushes_branch_and_worklog_start_line(repos):
    r = claim(repos["a"], "T77", "write-lock", "--name", "bizcoder-1")
    assert r.returncode == 0, r.stdout
    assert "refs/heads/task/T77-write-lock" in g(repos["a"], "ls-remote", "--heads", "origin")
    log = g(repos["a"], "show", "origin/task/T77-write-lock:docs/worklog/bizcoder-1.md")
    assert "T77 시작 (브랜치 task/T77-write-lock)" in log


@pytest.mark.parametrize("given, file", [("[claude-web- 173]", "claude-web-173"),
                                         ("[claude-web-lee2131@hanmail]", "claude-web-lee2131@hanmail")])
def test_name_with_space_or_brackets_uses_same_worklog(repos, given, file):
    """지침 첫 줄 대괄호 안 글자는 모양이 어떻든 이름 — 띄어쓰기·대괄호만 뺀다."""
    r = claim(repos["a"], "T77", "write-lock", "--name", given)
    assert r.returncode == 0, r.stdout
    log = g(repos["a"], "show", f"origin/task/T77-write-lock:docs/worklog/{file}.md")
    assert "T77 시작" in log


def test_other_clone_sees_claim_even_with_stale_refs(repos):
    """B 는 따로 받은 저장소라 아무것도 받지 않은 상태 — 도구가 먼저 fetch 해서 A 의 브랜치를 본다(11-25 겹침 사례)."""
    assert claim(repos["a"], "T77", "write-lock", "--name", "bizcoder-1").returncode == 0
    r = claim(repos["b"], "T77", "lock-all", "--name", "claude-local-1")
    assert r.returncode == 1, r.stdout
    assert "이미 누가" in r.stdout and "task/T77-write-lock" in r.stdout
    assert "task/T77-lock-all" not in g(repos["b"], "branch", "--list")


def test_single_branch_clone_still_sees_other_branches(tmp_path, repos):
    """main 만 받아 오는 복제본(--single-branch, 웹 작업자 등) — fetch 로는 남의 task 브랜치가 안 보여도 ls-remote 로 본다."""
    assert claim(repos["a"], "T77", "write-lock", "--name", "bizcoder-1").returncode == 0
    c = tmp_path / "c"
    g(tmp_path, "clone", "-q", "--single-branch", "-b", "main", str(repos["origin"]), str(c))
    g(c, "fetch", "-q", "--prune", "origin")
    assert "task/T77" not in g(c, "branch", "-r")  # 이 복제본의 fetch 로는 안 보임(제보된 상황)
    r = claim(c, "T77", "--check")
    assert r.returncode == 1, r.stdout
    assert "task/T77-write-lock" in r.stdout


def test_unpushed_branch_in_another_worktree_counts(repos):
    """같은 PC 의 다른 작업 폴더가 아직 안 올린 브랜치도 보인다."""
    g(repos["a2"], "switch", "-q", "-c", "task/T77-local-only")
    r = claim(repos["a"], "T77", "--check")
    assert r.returncode == 1, r.stdout
    assert "task/T77-local-only" in r.stdout and str(repos["a2"].name) in r.stdout


def test_done_or_waiting_for_teacher_is_not_claimed(repos):
    assert claim(repos["a"], "T78", "x", "--name", "w").returncode == 1
    r = claim(repos["a"], "T79", "x", "--name", "w")
    assert r.returncode == 1 and "결정" in r.stdout
    r = claim(repos["a"], "T54", "x", "--name", "w")
    assert r.returncode == 1 and "보류" in r.stdout
    r = claim(repos["a"], "T70", "x", "--name", "w")
    assert r.returncode == 1 and "프로젝트" in r.stdout


def test_same_worker_rerun_continues(repos):
    assert claim(repos["a"], "T77", "write-lock", "--name", "bizcoder-1").returncode == 0
    r = claim(repos["a"], "T77", "write-lock", "--name", "bizcoder-1")
    assert r.returncode == 0 and "이어서" in r.stdout


def test_skill_scoped_tasks_do_not_block_each_other(repos):
    assert claim(repos["a"], "T31", "s2b-buyer-korean", "--name", "w1", "--skill", "s2b-buyer").returncode == 0
    assert claim(repos["b"], "T31", "--check", "--skill", "iscream").returncode == 0
    assert claim(repos["b"], "T31", "--check", "--skill", "s2b-buyer").returncode == 1


def test_standing_task_needs_skill(repos):
    assert claim(repos["a"], "S1", "--check").returncode == 2


def test_dirty_worktree_is_refused(repos):
    (repos["a"] / "scratch.txt").write_text("x", encoding="utf-8")
    r = claim(repos["a"], "T77", "write-lock", "--name", "w")
    assert r.returncode == 2 and "커밋 안 한" in r.stdout


# --- 이어받기·--next (2026-11-27: 토큰이 끊겨 말없이 멈춘 일을 다른 작업자가 이어받게) ---

OLD = "2026-01-01T09:00:00+09:00"


def make_branch(repo: Path, branch: str, who: str, line: str, date: str | None = None) -> None:
    """남의 작업 브랜치를 손으로 만든다 — date 를 주면 그때 커밋한 것처럼(멈춘 브랜치)."""
    g(repo, "fetch", "-q", "origin")
    g(repo, "switch", "-q", "-c", branch, "origin/main")
    log = repo / "docs" / "worklog" / f"{who}.md"
    log.write_text(f"# {who} 일지\n\n- 2026-01-01 09:00 {line}\n", encoding="utf-8")
    g(repo, "add", ".")
    env = {**ENV, **({"GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date} if date else {})}
    r = subprocess.run(["git", "commit", "-q", "-m", f"docs: {who}"], cwd=repo, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    g(repo, "push", "-q", "-u", "origin", branch)
    g(repo, "switch", "-q", "--detach", "origin/main")


def make_branch_line(repo: Path, branch: str, who: str, line: str) -> None:
    """이미 있는 작업 브랜치의 일지에 한 줄 더 올린다."""
    g(repo, "switch", "-q", branch)
    log = repo / "docs" / "worklog" / f"{who}.md"
    log.write_text(log.read_text(encoding="utf-8") + f"- 2026-01-01 10:00 {line}\n", encoding="utf-8")
    g(repo, "add", ".")
    g(repo, "commit", "-q", "-m", f"docs: {who}")
    g(repo, "push", "-q", "origin", branch)
    g(repo, "switch", "-q", "--detach", "origin/main")


def test_stale_branch_is_taken_over_on_same_branch(repos):
    make_branch(repos["a"], "task/T77-write-lock", "claude-web-1", "T77 진행 — 잠금 함수까지, 다음: 시험", OLD)
    r = claim(repos["b"], "T77", "other-name", "--name", "claude-web-2")
    assert r.returncode == 0, r.stdout
    assert "이어받았어요" in r.stdout and "잠금 함수까지" in r.stdout
    assert "task/T77-other-name" not in g(repos["b"], "ls-remote", "--heads", "origin")  # 새 브랜치 안 만듦
    log = g(repos["b"], "show", "origin/task/T77-write-lock:docs/worklog/claude-web-2.md")
    assert "T77 이어받음 (브랜치 task/T77-write-lock" in log and "claude-web-1" in log
    # 이어받은 뒤에는 그 작업자가 주인 — 다시 돌리면 '이어서'
    assert "이어서" in claim(repos["b"], "T77", "x", "--name", "claude-web-2").stdout


def test_fresh_branch_is_not_taken_over(repos):
    make_branch(repos["a"], "task/T77-write-lock", "claude-web-1", "T77 시작 (브랜치 task/T77-write-lock)")
    r = claim(repos["b"], "T77", "--check")
    assert r.returncode == 1 and "이어받을 수 있음" in r.stdout


def test_quit_line_is_taken_over_right_away(repos):
    make_branch(repos["a"], "task/T77-write-lock", "claude-web-1", "T77 그만둠 — 사용량 끝, 다음: 시험 2개")
    r = claim(repos["b"], "T77", "--check")
    assert r.returncode == 0 and "이어받을 수 있어요" in r.stdout


@pytest.mark.parametrize("line", ["T77 PR 올림 — 다 했음", "T77 막힘 — 교사 PC 필요"])
def test_done_or_stuck_is_not_taken_over_even_when_old(repos, line):
    make_branch(repos["a"], "task/T77-write-lock", "claude-web-1", line, OLD)
    assert claim(repos["b"], "T77", "--check").returncode == 1


def test_second_taker_sees_first_takeover(repos, tmp_path):
    make_branch(repos["a"], "task/T77-write-lock", "claude-web-1", "T77 시작", OLD)
    assert claim(repos["b"], "T77", "x", "--name", "w2").returncode == 0
    c = tmp_path / "c"
    g(tmp_path, "clone", "-q", str(repos["origin"]), str(c))
    r = claim(c, "T77", "x", "--name", "w3")
    assert r.returncode == 1 and "이미 누가" in r.stdout


def test_next_picks_takeover_before_new_work(repos):
    make_branch(repos["a"], "task/T77-write-lock", "claude-web-1", "T77 진행 — 반쯤", OLD)
    r = claim(repos["b"], "--next", "--check")
    assert r.returncode == 0 and "T77" in r.stdout and "이어받기" in r.stdout
    assert "task/T98" not in g(repos["b"], "ls-remote", "--heads", "origin")  # --check 는 아무것도 안 바꿈
    r = claim(repos["b"], "--next", "--name", "w2")
    assert r.returncode == 0 and "이어받았어요" in r.stdout


def test_next_follows_section_order_and_grade(repos):
    r = claim(repos["b"], "--next", "--name", "w2")
    assert r.returncode == 0 and "T98" in r.stdout  # K 가 I 보다 먼저
    assert "refs/heads/task/T98-work" in g(repos["b"], "ls-remote", "--heads", "origin")
    # 사람이 바뀌면(T98 은 방금 잡혀 바쁨) R 은 P 일(T99)을 건너뛰고 I 의 T77, P 는 T99
    assert "T77" in claim(repos["a"], "--next", "--check").stdout
    assert "T99" in claim(repos["a"], "--next", "--check", "--grade", "P").stdout


def test_next_never_picks_sections_outside_order_or_standing(repos):
    for n in ("T98", "T77", "T31"):
        make_branch(repos["a"], f"task/{n}-busy", "w1", f"{n} 시작")
    r = claim(repos["b"], "--next", "--name", "w2")
    assert r.returncode == 1 and "상시 일" in r.stdout and "T80" not in r.stdout


# --- 검토(2026-11-27)에서 나온 경우 ---

def test_takeover_works_in_single_branch_clone(tmp_path, repos):
    """main 만 받는 복제본에서도 이어받기가 되고, 실패해도 남의 일지가 스테이징된 채 남지 않는다."""
    make_branch(repos["a"], "task/T77-write-lock", "claude-web-1", "T77 진행 — 반쯤", OLD)
    c = tmp_path / "c"
    g(tmp_path, "clone", "-q", "--single-branch", "-b", "main", str(repos["origin"]), str(c))
    r = claim(c, "T77", "x", "--name", "w3")
    assert r.returncode == 0, r.stdout
    assert "이어받았어요" in r.stdout
    assert g(c, "status", "--porcelain") == ""


def test_returning_first_worker_is_not_owner_after_takeover(repos, tmp_path):
    make_branch(repos["a"], "task/T77-write-lock", "claude-web-1", "T77 시작 (브랜치 task/T77-write-lock)", OLD)
    assert claim(repos["b"], "T77", "x", "--name", "w2").returncode == 0
    r = claim(repos["a"], "T77", "x", "--name", "claude-web-1")
    assert r.returncode == 1, r.stdout
    assert "w2 가 이어받음" in r.stdout


def test_merged_branch_does_not_block_or_get_taken_over(repos):
    make_branch(repos["a"], "task/T77-work", "claude-web-1", "T77 그만둠 — 절반 합침", OLD)
    g(repos["a"], "push", "-q", "origin", "origin/task/T77-work:refs/heads/main")  # main 에 다 합쳐짐(ff)
    r = claim(repos["b"], "T77", "work", "--name", "w2")
    assert r.returncode == 0, r.stdout
    assert "잡았어요" in r.stdout and "task/T77-work-2" in r.stdout  # 같은 이름이 있어 -2


@pytest.mark.parametrize("line", ["T77 그만둠 — 겹침", "T77 막힘 — 교사 PC 필요", "T77 PR 올림 — 다 했음"])
def test_next_does_not_hand_back_my_ended_task(repos, line):
    """내가 끝낸(그만둠·막힘·PR 올림) 일을 --next 가 '내 일'로 계속 돌려주지 않고 다음 일로 간다."""
    make_branch(repos["a"], "task/T77-write-lock", "w1", "T77 시작 (브랜치 task/T77-write-lock)", OLD)
    make_branch_line(repos["a"], "task/T77-write-lock", "w1", line)
    r = claim(repos["b"], "--next", "--name", "w1")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "T77 는 이미" not in r.stdout and "T77 를 이어받았어요" not in r.stdout
    assert "T98" in r.stdout
    # 번호를 직접 적으면 예전처럼 이어서 할 수 있다
    r = claim(repos["b"], "T77", "x", "--name", "w1")
    assert r.returncode == 0 and "이어서" in r.stdout, r.stdout


def test_next_returns_my_task_while_in_progress(repos):
    make_branch(repos["a"], "task/T77-write-lock", "w1", "T77 시작 (브랜치 task/T77-write-lock)", OLD)
    make_branch_line(repos["a"], "task/T77-write-lock", "w1", "T77 합칠 준비 — 절반, 계속")
    r = claim(repos["b"], "--next", "--name", "w1")
    assert r.returncode == 0 and "T77 는 이미 w1" in r.stdout, r.stdout


def test_next_skips_failed_takeover(repos):
    """이 PC 의 다른 작업 폴더가 쓰는 멈춘 브랜치는 이어받기 후보가 아니다 → 다음 일로."""
    make_branch(repos["a"], "task/T98-big", "claude-web-1", "T98 진행", OLD)
    g(repos["a2"], "switch", "-q", "task/T98-big")  # a 와 a2 는 브랜치 목록을 같이 씀 — 같은 PC 의 다른 작업 폴더가 그 브랜치를 씀
    r = claim(repos["a"], "--next", "--check")
    assert r.returncode == 0 and "T99" not in r.stdout and "T77" in r.stdout, r.stdout


# --- S8: TASKS 에 고를 일이 없으면 열린 이슈가 있는 스킬을 맡음(교사 요청 2026-11-28) ---

DONE_TASKS = """# 할 일

> 고르는 순서(claim_task.py --next): K

## K. 큰 일

| 번호 | 할 일 | 상태 |
|---|---|---|
| T98 | 끝난 일 | R · 완료 |

## S. 상시 일

| 번호 | 할 일 | 등급 |
|---|---|---|
| S8 | 스킬 하나의 열린 이슈 고치기 | R |
"""


def issues(open_n: int, solved_n: int = 1) -> str:
    body = "# 이슈\n\n## 🔵 진행 중\n\n### 📄 기존 ing.md 내용\n\n" + "".join(f"### ISSUE-{i:03d}: 열림 {i}\n- 할 일\n\n" for i in range(1, open_n + 1))
    body += "## 📌 백로그\n\n_없음_\n\n## 🟢 해결됨\n\n"
    return body + "".join(f"### ISSUE-{100 + i}: 끝남\n" for i in range(solved_n))


def make_issue_repo(tmp_path, specs, tasks=DONE_TASKS):
    """specs: [(스킬, 열린 이슈 수, 상태)]. 작업자 a·b 의 복제본을 돌려준다."""
    origin = tmp_path / "origin.git"
    g(tmp_path, "init", "--bare", "-b", "main", str(origin))
    seed = tmp_path / "seed"
    g(tmp_path, "clone", "-q", str(origin), str(seed))
    (seed / "docs" / "worklog").mkdir(parents=True)
    (seed / "docs" / "TASKS.md").write_text(tasks, encoding="utf-8")
    (seed / "docs" / "worklog" / "README.md").write_text("# 일지\n", encoding="utf-8")
    for skill, n, status in specs:
        d = seed / "skills" / skill
        d.mkdir(parents=True)
        (d / "ISSUES.md").write_text(issues(n), encoding="utf-8")
        (d / "SKILL.md").write_text(f"---\nname: {skill}\nmetadata:\n  status: {status}\n---\n", encoding="utf-8")
    g(seed, "add", ".")
    g(seed, "commit", "-q", "-m", "init")
    g(seed, "push", "-q", "origin", "HEAD:main")
    a, b = tmp_path / "a", tmp_path / "b"
    g(tmp_path, "clone", "-q", str(origin), str(a))
    g(tmp_path, "clone", "-q", str(origin), str(b))
    return {"a": a, "b": b}


@pytest.fixture()
def issue_repos(tmp_path):
    return make_issue_repo(tmp_path, [("teacherlesson-assistant", 1, "개발"), ("admin-a", 3, "운영"),
                                      ("admin-b", 0, "운영"), ("old-thing", 5, "보관")])


def test_skills_ranking_bundle_first_skips_solved_and_shelved(issue_repos):
    r = claim(issue_repos["a"], "--skills")
    assert r.returncode == 0, r.stdout
    lines = [l for l in r.stdout.splitlines() if l[:3].strip().rstrip(".").isdigit()]
    assert "teacherlesson-assistant" in lines[0] and "admin-a" in lines[1] and len(lines) == 2, r.stdout


def test_next_falls_back_to_s8_and_spreads_workers(issue_repos):
    first = claim(issue_repos["a"], "--next", "--check").stdout
    skill = first.split("S8 (")[1].split(")")[0]
    assert f"S8 ({skill})" not in claim(issue_repos["a"], "--next", "--check", "--not-skill", skill, "x").stdout  # 빼 달라는 스킬
    r = claim(issue_repos["a"], "--next", "--name", "w1")
    assert r.returncode == 0 and "S8 (teacherlesson-assistant)" in r.stdout, r.stdout
    assert g(issue_repos["a"], "branch", "--show-current") == "task/S8-teacherlesson-assistant"
    r = claim(issue_repos["b"], "--next", "--name", "w2")  # 앞 스킬은 w1 이 막 잡음 → 다음 스킬
    assert r.returncode == 0 and "S8 (admin-a)" in r.stdout, r.stdout
    r = claim(issue_repos["a"], "--next", "--check", "--name", "w1")  # 다시 물으면 내 일
    assert "이미 w1 가 잡은 일" in r.stdout, r.stdout


def test_similar_skill_names_do_not_collide(tmp_path):
    """exam-grader 와 exam-graderV2: 한쪽을 잡아도 다른 쪽은 비어 있고, 남의 브랜치를 이어받지 않는다(검토 2026-11-28)."""
    r = make_issue_repo(tmp_path, [("exam-graderV2", 3, "운영"), ("exam-grader", 1, "운영")])
    assert claim(r["a"], "--next", "--name", "w1").returncode == 0
    assert g(r["a"], "branch", "--show-current") == "task/S8-exam-graderv2"
    out = claim(r["b"], "--next", "--check", "--name", "w2").stdout
    assert "S8 (exam-grader) (새로 잡기)" in out, out


def test_mine_s8_comes_before_new_t_task_and_works_from_subfolder(issue_repos):
    a, b = issue_repos["a"], issue_repos["b"]
    assert claim(a, "--next", "--name", "w1").returncode == 0
    # 교사가 TASKS 에 새 일을 연다
    tasks = (b / "docs" / "TASKS.md").read_text(encoding="utf-8").replace("| T98 | 끝난 일 | R · 완료 |", "| T98 | 새 일 | R · 열림 |")
    (b / "docs" / "TASKS.md").write_text(tasks, encoding="utf-8")
    g(b, "commit", "-q", "-am", "T98 열기")
    g(b, "push", "-q", "origin", "HEAD:main")
    out = claim(a / "docs", "--next", "--check", "--name", "w1").stdout  # 하위 폴더에서
    assert "S8 는 이미 w1 가 잡은 일" in out, out
    out = claim(b / "docs", "--skills").stdout
    assert "teacherlesson-assistant" in out and "이슈 1 " in out, out  # 옮김 제목은 세지 않음


def test_local_only_skill_skipped_for_r_grade_and_allowed_for_p(tmp_path):
    """util-chrome-profiles 는 --grade R(클로드 웹 등)에서 건너뛰고, --grade P(교사 PC 로컬 IDE/CLI)만 잡는다."""
    r = make_issue_repo(tmp_path, [("util-chrome-profiles", 5, "개발"), ("admin-a", 1, "운영")])
    # R 등급 --next 는 util-chrome-profiles 를 건너뛰고 admin-a 를 고른다
    res_r = claim(r["a"], "--next", "--name", "claude-web-1")
    assert res_r.returncode == 0 and "S8 (admin-a)" in res_r.stdout, res_r.stdout
    # R 등급에서 --skill util-chrome-profiles 직접 지정도 막는다
    res_direct = claim(r["b"], "S8", "fix", "--skill", "util-chrome-profiles", "--name", "claude-web-1")
    assert res_direct.returncode == 1 and "로컬 작업자" in res_direct.stdout, res_direct.stdout
    # P 등급 --next 는 util-chrome-profiles 를 잡을 수 있다
    res_p = claim(r["b"], "--next", "--grade", "P", "--name", "ag-1")
    assert res_p.returncode == 0 and "S8 (util-chrome-profiles)" in res_p.stdout, res_p.stdout


def merge_to_main(repo: Path, branch: str) -> None:
    """그 브랜치를 main 에 그대로 합침(ff)."""
    g(repo, "push", "-q", "origin", f"{branch}:refs/heads/main")
    g(repo, "fetch", "-q", "origin")


def test_others_branch_without_claim_line_is_not_mine(issue_repos):
    """내 옛 '시작' 줄이 main 에 있어도, 시작 줄 없이 남은 남의 브랜치(합친 뒤 일지만 더 올림)를 내 일로 보지 않는다."""
    a, b = issue_repos["a"], issue_repos["b"]
    make_branch(a, "task/S8-admin-a", "w1", "S8 (admin-a) 시작 (브랜치 task/S8-admin-a)")
    merge_to_main(a, "origin/task/S8-admin-a")
    make_branch(a, "task/S8-teacherlesson-assistant-together", "w2", "S8 (teacherlesson-assistant) PR 올림 — 합쳐짐")
    r = claim(b, "--next", "--name", "w1")
    assert r.returncode == 0 and "이미 w1" not in r.stdout, r.stdout
    assert "S8 (admin-a)" in r.stdout, r.stdout  # 남의 PR 대기 브랜치는 건너뛰고 다음 스킬


def test_my_merged_local_branch_left_behind_is_not_mine(issue_repos):
    """다 합쳐지고 원격에서 지운 내 로컬 브랜치가 남아 있어도 '이미 잡은 일'이 아니라 새로 잡는다."""
    a = issue_repos["a"]
    assert claim(a, "--next", "--name", "w1").returncode == 0
    merge_to_main(a, "task/S8-teacherlesson-assistant")
    g(a, "push", "-q", "origin", "--delete", "task/S8-teacherlesson-assistant")
    g(a, "switch", "-q", "--detach", "origin/main")
    r = claim(a, "--next", "--name", "w1")
    assert r.returncode == 0 and "이미 w1" not in r.stdout, r.stdout
    assert g(a, "branch", "--show-current") == "task/S8-teacherlesson-assistant-2", r.stdout


def test_my_branch_continued_after_partial_merge_is_still_mine(issue_repos):
    """'합칠 준비'로 한 번 합쳐진 뒤 같은 브랜치에 일지 없이 더 올려도 내 일이다."""
    a, b = issue_repos["a"], issue_repos["b"]
    assert claim(a, "--next", "--name", "w1").returncode == 0
    merge_to_main(a, "task/S8-teacherlesson-assistant")
    (a / "more.txt").write_text("더\n", encoding="utf-8")
    g(a, "add", "more.txt")
    g(a, "commit", "-q", "-m", "more")
    g(a, "push", "-q", "origin", "task/S8-teacherlesson-assistant")
    r = claim(b, "--next", "--check", "--name", "w1")
    assert "이미 w1 가 잡은 일" in r.stdout, r.stdout
    r = claim(b, "--next", "--check", "--name", "w2")
    assert "S8 (teacherlesson-assistant)" not in r.stdout, r.stdout


# ───────── --next 의 '서로 검토·합치기' 단계 (tools/pr_queue.py, GitHub 는 가짜) ─────────

sys.path.insert(0, str(TOOL.parent))
import claim_task as ct  # noqa: E402
import pr_queue as pq  # noqa: E402


def _fake_pr(number, authors, reviewed, now):
    head = now - timedelta(hours=5)
    reviews = [pq.Review("rev", "통과", "ok", now - timedelta(hours=4))] if reviewed else []
    files = [{"filename": "skills/x/ISSUES.md", "status": "modified", "patch": "@@\n+a", "changes": 1}]
    return pq.Pr(number=number, title="t", branch=f"task/S8-x{number}", draft=False, head_sha="abc", body="", files=files,
                 authors=set(authors), mergeable=True, ci="success", ci_note="1개 통과", head_time=head, reviews=reviews)


@pytest.fixture()
def peer(monkeypatch):
    state = {"prs": []}
    monkeypatch.setattr(pq, "detect_repo", lambda *a, **k: "o/r")
    monkeypatch.setattr(pq, "GhApi", lambda repo: object())
    monkeypatch.setattr(pq, "load_open", lambda api, *a, **k: state["prs"])
    monkeypatch.setattr(ct, "tasks_text", lambda: TASKS)
    now = datetime.now(timezone.utc)

    def call(name="me", **kw):
        return ct.peer_step(argparse.Namespace(name=name, no_peer=kw.get("no_peer", False)))
    return state, call, now


def test_peer_step_suggests_review_merge_fix_in_that_order(peer, capsys):
    state, call, now = peer
    assert call() is None
    state["prs"] = [_fake_pr(3, ["bob"], False, now)]
    assert call() == 0
    out = capsys.readouterr().out
    assert "남의 PR #3 검토하기" in out and "--review 3 --name me" in out
    state["prs"] = [_fake_pr(3, ["bob"], False, now), _fake_pr(4, ["bob"], True, now)]
    assert call() == 0
    out = capsys.readouterr().out
    assert "PR #4 합치기" in out and "--merge 4 --name me" in out        # 합칠 수 있는 것이 검토보다 먼저
    mine = _fake_pr(5, ["me"], False, now)
    mine.mergeable = False
    state["prs"].append(mine)
    call()
    assert "내 PR #5 고치기" in capsys.readouterr().out


def test_peer_step_never_suggests_my_own_pr_for_review_or_merge(peer):
    state, call, now = peer
    state["prs"] = [_fake_pr(3, ["me"], False, now), _fake_pr(4, ["me"], True, now)]
    assert call() is None


def test_peer_step_skipped_by_flag_missing_name_or_github_error(peer, monkeypatch, capsys):
    state, call, now = peer
    state["prs"] = [_fake_pr(3, ["bob"], False, now)]
    assert call(no_peer=True) is None
    assert call(name=None) is None

    def boom(api, *a, **k):
        raise pq.ApiError("gh 를 못 찾았어요")
    monkeypatch.setattr(pq, "load_open", boom)
    assert call() is None
    assert "건너뛰어요" in capsys.readouterr().out


def test_peer_step_skipped_when_origin_is_not_github(peer, monkeypatch):
    state, call, now = peer
    state["prs"] = [_fake_pr(3, ["bob"], False, now)]
    monkeypatch.setattr(pq, "detect_repo", lambda *a, **k: None)
    assert call() is None


def _ns(name):
    return argparse.Namespace(name=name, grade="R", stale_hours=2.0, check=False, desc=None, no_peer=False, number=None, skill=None)


def test_next_does_peer_work_before_new_task_but_after_my_own(repos, peer, monkeypatch, capsys):
    state, call, now = peer
    monkeypatch.chdir(repos["a"])
    ct.remote_task_heads.cache_clear()
    state["prs"] = [_fake_pr(3, ["bob"], False, now)]
    ct.git("fetch", "--quiet", "--prune", "origin")
    # 내 일이 없으면 검토가 먼저 — 새 일(T98 등)을 잡지 않는다
    assert ct.run_next(_ns("bizcoder-1")) == 0
    assert "검토하기" in capsys.readouterr().out
    assert "task/" not in g(repos["a"], "ls-remote", "--heads", "origin")
    # 내가 하던 일이 있으면 그것이 먼저 — 검토 단계를 부르지 않는다
    assert claim(repos["a"], "T77", "write-lock", "--name", "bizcoder-1").returncode == 0
    ct.remote_task_heads.cache_clear()
    monkeypatch.setattr(ct, "peer_step", lambda a: (_ for _ in ()).throw(AssertionError("내 일이 먼저")))
    assert ct.run_next(_ns("bizcoder-1")) == 0
    assert "이미 bizcoder-1 가 잡은 일" in capsys.readouterr().out


def test_next_accepts_no_peer_flag_and_goes_on(repos):
    r = claim(repos["a"], "--next", "--check", "--no-peer", "--name", "bizcoder-1")
    assert r.returncode == 0, r.stdout
    assert "다음 일" in r.stdout


# ───────── 묶음(--bundle, docs/bundles/<이름>.md — 교사 2026-12-28) ─────────

BUNDLE = """# 그림책

- 부르는 말: 그림책, 책 읽어주기
- 스킬: personal-storybook-reader

| 번호 | 할 일 | 고칠 파일 | 먼저 | 끝난 기준 | 등급·상태 |
|---|---|---|---|---|---|
| T201 | 제목 | 새 `core/…/TitleMatcher.kt`, `ISSUES.md` | | 시험 | R · 열림 |
| T202 | 아기 화면 | `app/…/MainActivity.kt`·`a.xml` | | 시험 | R · 열림 |
| T203 | 넘김 | `MainActivity.kt`, `ISSUES.md` | | 시험 | R · 열림 |
| T204 | 잇기 | `Link.kt` | T201, T202 | 시험 | R · 열림 |
| T205 | 폰 | `Phone.kt` | | 폰 | P · 열림 |
"""


def put_bundle(repos, text=BUNDLE):
    a = repos["a"]
    (a / "docs" / "bundles").mkdir(exist_ok=True)
    (a / "docs" / "bundles" / "storybook.md").write_text(text, encoding="utf-8")
    g(a, "add", ".")
    g(a, "commit", "-q", "-m", "plan")
    g(a, "push", "-q", "origin", "HEAD:main")


def bundle(cwd, name, *more, word="그림책"):
    return claim(cwd, "--next", "--bundle", word, "--no-peer", "--name", name, *more)


def land(cwd, branch):
    """PR 이 합쳐진 것처럼: 합치기 커밋을 main 에."""
    g(cwd, "fetch", "-q", "origin")
    g(cwd, "switch", "-q", "--detach", "origin/main")
    g(cwd, "merge", "-q", "--no-ff", f"origin/{branch}", "-m", f"merge: {branch} (PR #1)")
    g(cwd, "push", "-q", "origin", "HEAD:main")


def test_bundle_gives_different_files_then_waits_then_unlocks_after_merge(repos):
    put_bundle(repos)
    r = bundle(repos["a"], "w1")
    assert r.returncode == 0 and "T201 를 잡았어요" in r.stdout, r.stdout + r.stderr
    r = bundle(repos["b"], "w2", word="책읽어주기")                    # 띄어쓰기가 달라도 같은 묶음
    assert r.returncode == 0 and "T202 를 잡았어요" in r.stdout, r.stdout + r.stderr
    r = bundle(repos["a2"], "w3")                                     # 남은 것은 모두 기다릴 까닭이 있음
    assert r.returncode == 1, r.stdout
    assert "T203 같은 파일을 T202 가 고치는 중" in r.stdout
    assert "T204 먼저 T201·T202 가 합쳐져야 함" in r.stdout
    assert "T205 교사 PC 몫" in r.stdout
    assert "5개 중 끝 0 · 진행 중 2 · 남음 3" in r.stdout
    assert "T205" in bundle(repos["a2"], "pc", "--grade", "P", "--check").stdout.split("다음 일")[1]
    land(repos["a2"], "task/T202-work")                               # 상태 칸을 안 고쳐도 합친 줄 안다
    r = bundle(repos["a2"], "w3")
    assert r.returncode == 0 and "T203 를 잡았어요" in r.stdout, r.stdout + r.stderr


def test_bundle_returns_my_work_first_and_takes_over_stopped_work(repos):
    put_bundle(repos)
    assert bundle(repos["a"], "w1").returncode == 0
    assert "이미 w1 가 잡은 일" in bundle(repos["a"], "w1").stdout
    r = bundle(repos["b"], "w2", "--stale-hours", "0")
    assert r.returncode == 0 and "T201 를 이어받았어요" in r.stdout, r.stdout + r.stderr


def test_rescue_flag_does_not_take_work_that_is_going_on(repos):
    put_bundle(repos)
    assert bundle(repos["a"], "w1").returncode == 0
    r = bundle(repos["b"], "w2", "--rescue", "--check")
    assert "T202" in r.stdout and "이어받" not in r.stdout, r.stdout


def third_window(repos, tmp_path):
    c = tmp_path / "c"
    g(tmp_path, "clone", "-q", str(repos["origin"]), str(c))
    return c


def test_rescue_with_name_takes_only_that_workers_branch_once(repos, tmp_path):
    put_bundle(repos)
    assert "T201 를 잡았어요" in bundle(repos["a"], "w1").stdout
    assert "T202 를 잡았어요" in bundle(repos["a2"], "w3").stdout
    r = bundle(repos["b"], "w2", "--rescue", "--check")               # 이름 없이는 하는 중인 가지를 안 가져감
    assert "이어받" not in r.stdout, r.stdout
    r = bundle(repos["b"], "w2", "--rescue", "w1")
    assert r.returncode == 0 and "T201 를 이어받았어요" in r.stdout, r.stdout + r.stderr
    c = third_window(repos, tmp_path)
    for more in (("--rescue", "w1"), ("--rescue",)):                  # 뒤에 온 창은 w2 가 하는 중인 것을 못 가져감
        r = bundle(c, "w4", "--check", *more)
        assert "이어받" not in r.stdout, r.stdout + r.stderr


def test_rescue_with_name_works_the_same_for_s8(repos, tmp_path):
    only_pc_left = BUNDLE.replace("R · 열림", "완료")
    put_bundle(repos, only_pc_left)
    r = claim(repos["a"], "S8", "cover", "--skill", "personal-storybook-reader", "--name", "w1")
    assert r.returncode == 0, r.stdout + r.stderr
    for more in (("--rescue",), ("--rescue", "w3")):
        r = bundle(repos["b"], "w2", "--check", *more)
        assert "이어받" not in r.stdout, r.stdout + r.stderr
    r = bundle(repos["b"], "w2", "--rescue", "w1")
    assert r.returncode == 0 and "를 이어받았어요" in r.stdout, r.stdout + r.stderr
    r = bundle(third_window(repos, tmp_path), "w4", "--rescue", "w1", "--check")
    assert "이어받" not in r.stdout, r.stdout + r.stderr


def test_nameless_rescue_takes_a_pr_at_once_only_when_its_writer_quit(repos, peer, monkeypatch, capsys):
    state, call, now = peer
    for k in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(k, ENV[k])
    put_bundle(repos)
    assert bundle(repos["a"], "w1").returncode == 0
    log = repos["a"] / "docs" / "worklog" / "w1.md"
    log.write_text(log.read_text(encoding="utf-8") + "- 2027-01-02 10:00 T201 그만둠 — 다음: 시험\n", encoding="utf-8")
    g(repos["a"], "add", str(log))
    g(repos["a"], "commit", "-q", "-m", "quit")
    g(repos["a"], "push", "-q")
    monkeypatch.chdir(repos["b"])
    g(repos["b"], "fetch", "-q", "origin")
    red = _fake_pr(7, ["w1"], False, now)
    red.branch = "task/T201-work"
    red.reviews = [pq.Review("rev", "고칠 것", "시험 셋을 더해 주세요", now - timedelta(minutes=10))]
    state["prs"] = [red]
    for f in (ct.bundle_files, ct.merged_numbers, ct.remote_task_heads):
        f.cache_clear()
    ns = argparse.Namespace(name="w2", grade="R", stale_hours=2.0, check=True, desc=None, no_peer=False,
                            bundle="그림책", rescue="")
    assert ct.run_bundle(ns) == 0
    assert "PR #7 이어받아 고치기" in capsys.readouterr().out
    ct.remote_task_heads.cache_clear()
    ct.bundle_files.cache_clear()


def test_bundle_tasks_never_come_from_plain_next_and_unknown_bundle_asks_for_a_plan(repos):
    put_bundle(repos)
    assert "T98" in claim(repos["b"], "--next", "--check", "--no-peer", "--name", "w").stdout
    r = bundle(repos["b"], "w", word="없는것")
    assert r.returncode == 1 and "계획부터" in r.stdout and "README.md" in r.stdout


def test_bundle_all_done_and_broken_row_are_said_out_loud(repos):
    put_bundle(repos, BUNDLE.replace("R · 열림", "완료").replace("P · 열림", "완료") + "| T206 | 칸 | 모자람 |\n")
    r = bundle(repos["b"], "w")
    assert r.returncode == 1 and "모두 끝났어요" in r.stdout and "T206" in r.stdout


def test_skill_in_a_running_bundle_is_left_out_of_s8(repos, monkeypatch):
    put_bundle(repos)
    monkeypatch.chdir(repos["a"])
    for f in (ct.bundle_files, ct.merged_numbers):
        f.cache_clear()
    assert ct.active_bundle_skills() == {"personal-storybook-reader"}
    put_bundle(repos, BUNDLE.replace("R · 열림", "완료").replace("P · 열림", "완료"))
    ct.git("fetch", "--quiet", "origin")
    for f in (ct.bundle_files, ct.merged_numbers):
        f.cache_clear()
    assert ct.active_bundle_skills() == set()
    ct.bundle_files.cache_clear()


def test_bundle_pr_matches_exact_s8_skill_boundary():
    skills = {"personal-storybook-reader"}
    args = ("docs/bundles/storybook.md", {"T201"}, set(), skills, [])
    assert ct.bundle_pr_matches("task/S8-personal-storybook-reader-cover-gear-keyboard", *args)
    assert not ct.bundle_pr_matches("task/S8-personal-storybook-readerv2", *args)
    assert not ct.bundle_pr_matches("task/S8-other-personal-storybook-reader", *args)


def test_bundle_s8_waits_two_hours_even_with_rescue(repos, monkeypatch, capsys):
    put_bundle(repos)
    monkeypatch.chdir(repos["a"])
    ct.bundle_files.cache_clear()
    seen_limits, picked = [], []
    monkeypatch.setattr(ct, "peer_step", lambda *a, **k: None)
    monkeypatch.setattr(ct, "_pick", lambda a, picks, kinds: picked.append((picks, kinds)) or None)

    def evaluate(number, skill, name, limit, for_next=False, rescue=None):
        if number == "S8":
            seen_limits.append(limit)
            return {"action": "takeover" if limit == 0 else "busy", "branches": ["origin/task/S8-personal-storybook-reader-old"]}
        return {"action": "blocked", "why": "시험에서 막음"}

    monkeypatch.setattr(ct, "evaluate", evaluate)
    ns = argparse.Namespace(name="w2", grade="R", stale_hours=2.0, check=True, desc=None,
                            no_peer=False, bundle="그림책", rescue=None)
    assert ct.run_bundle(ns) == 1
    assert seen_limits == [2.0] and all(kinds != ("takeover",) for _, kinds in picked)
    ns.rescue = ""
    assert ct.run_bundle(ns) == 1
    assert seen_limits == [2.0, 2.0]  # 소진 안 된 남의 S8 까지 넘어가지 않게
    assert all(kinds != ("takeover",) for _, kinds in picked)
    ct.bundle_files.cache_clear()


def test_bundle_first_line_counts_s8_outside_the_table(repos, monkeypatch, capsys):
    put_bundle(repos)
    monkeypatch.chdir(repos["a"])
    ct.bundle_files.cache_clear()
    monkeypatch.setattr(ct, "same_task_branches",
                        lambda number, skill: ["origin/task/S8-personal-storybook-reader"] if number == "S8" else [])
    monkeypatch.setattr(ct, "is_merged", lambda b: False)
    monkeypatch.setattr(ct, "branch_state", lambda b: {"branch": b, "hours": 5.0, "who": "w1", "kind": "진행",
                                                       "elsewhere": None, "last": "", "lines": []})
    monkeypatch.setattr(ct, "peer_step", lambda *a, **k: 0)
    ns = argparse.Namespace(name="w2", grade="R", stale_hours=2.0, check=True, desc=None,
                            no_peer=False, bundle="그림책", rescue=False)
    ct.run_bundle(ns)
    assert "표 밖 S8 1개(멈춤 1)" in capsys.readouterr().out.splitlines()[0]
    monkeypatch.setattr(ct, "branch_state", lambda b: {"branch": b, "hours": 5.0, "who": "w1", "kind": "PR 올림",
                                                       "elsewhere": None, "last": "", "lines": []})
    ct.run_bundle(ns)
    assert "표 밖 S8 1개(「PR 올림」 기록 1)" in capsys.readouterr().out.splitlines()[0]
    ct.bundle_files.cache_clear()


def test_bundle_rescues_a_stopped_pr_with_changes_requested(repos, peer, monkeypatch, capsys):
    state, call, now = peer
    for k in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(k, ENV[k])                                  # CI 에는 git 사용자 이름이 없음
    put_bundle(repos)
    assert bundle(repos["a"], "w1").returncode == 0                    # w1 이 T201 을 잡고 PR 뒤 사용량이 끝남
    monkeypatch.chdir(repos["b"])
    g(repos["b"], "fetch", "-q", "origin")
    red = _fake_pr(7, ["w1"], False, now)
    red.branch = "task/T201-work"
    red.reviews = [pq.Review("rev", "고칠 것", "시험 셋을 더해 주세요", now - timedelta(hours=3))]
    state["prs"] = [red]
    ns = argparse.Namespace(name="w2", grade="R", stale_hours=2.0, check=False, desc=None, no_peer=False, bundle="그림책")

    def go():
        for f in (ct.bundle_files, ct.merged_numbers, ct.remote_task_heads):
            f.cache_clear()
        return ct.run_bundle(ns)
    red.reviews[0].time = now - timedelta(minutes=10)                  # 방금 달린 것은 쓴 사람 몫 → 다른 일
    ns.check = True
    assert go() == 0
    assert "T202" in capsys.readouterr().out
    for not_w1 in ("", "w9"):                                          # 이름 없는 --rescue·다른 이름은 2시간 규칙 그대로
        ns.rescue = not_w1
        assert go() == 0
        assert "PR #7" not in capsys.readouterr().out, not_w1
    ns.rescue = "w1"                                                   # 책임자가 w1 소진을 확인하고 부르면 바로
    assert go() == 0
    assert "PR #7 이어받아 고치기" in capsys.readouterr().out
    ns.rescue = None
    ns.check, red.reviews[0].time = False, now - timedelta(hours=3)
    assert go() == 0
    out = capsys.readouterr().out
    assert "T201 를 이어받았어요" in out and "시험 셋을 더해 주세요" in out
    ct.remote_task_heads.cache_clear()
    red.authors = {"w1", "w2"}
    assert ct.handed_over(red, "w1") and not ct.handed_over(red, "w2")   # 돌아온 w1 에게는 고치라고 하지 않음
    # 먼저 온 창(w2)이 이어받았으면, 같은 이름으로 뒤에 온 창은 못 가져간다(PR 목록이 옛 시각 그대로여도)
    ns.name, ns.check = "w3", True
    for late in ("w1", ""):
        ns.rescue = late
        go()
        assert "PR #7" not in capsys.readouterr().out, late
    ct.remote_task_heads.cache_clear()
    ct.bundle_files.cache_clear()


def test_bundle_includes_only_the_open_prs_named_in_the_note(repos, peer, monkeypatch, capsys):
    state, call, now = peer
    put_bundle(repos, BUNDLE.replace("- 스킬:", "- 열린 PR: #9\n- 스킬:"))
    monkeypatch.chdir(repos["b"])
    g(repos["b"], "fetch", "-q", "origin")
    for f in (ct.bundle_files, ct.merged_numbers, ct.remote_task_heads):
        f.cache_clear()
    state["prs"] = [_fake_pr(8, ["bob"], False, now), _fake_pr(9, ["bob"], False, now)]
    ns = argparse.Namespace(name="w2", grade="R", stale_hours=2.0, check=True, desc=None, no_peer=False, bundle="그림책")
    assert ct.run_bundle(ns) == 0
    assert "PR #9 검토하기" in capsys.readouterr().out
    ct.bundle_files.cache_clear()


def test_shallow_clone_unshallows_and_refuses_when_still_shallow(tmp_path, monkeypatch, capsys):
    """얕은 복제본(--depth 1)이면 먼저 --unshallow 하고, 그래도 얕으면 새 일을 주지 않고 안내한다."""
    origin = tmp_path / "origin.git"
    g(tmp_path, "init", "--bare", "-b", "main", str(origin))
    seed = tmp_path / "seed"
    g(tmp_path, "clone", "-q", str(origin), str(seed))
    (seed / "docs" / "bundles").mkdir(parents=True)
    (seed / "docs" / "bundles" / "book.md").write_text(
        "# 그림책\n- 부르는 말: 그림책\n- 스킬: storybook\n\n| 번호 | 할 일 | 고칠 파일 | 먼저 | 끝난 기준 | 등급·상태 |\n"
        "|---|---|---|---|---|---|\n| T272 | 첫 일 | `a.py` | | 됨 | R · 열림 |\n",
        encoding="utf-8",
    )
    g(seed, "add", ".")
    g(seed, "commit", "-q", "-m", "init")
    # T272 가 이미 합쳐진 merge 커밋(--no-ff)을 만든 뒤, 그 위에 커밋을 더 쌓아 depth 1 이 못 보게 한다.
    g(seed, "checkout", "-q", "-b", "task/T272-first")
    (seed / "a.py").write_text("x = 1\n", encoding="utf-8")
    g(seed, "add", "a.py")
    g(seed, "commit", "-q", "-m", "T272 work")
    g(seed, "checkout", "-q", "main")
    g(seed, "merge", "-q", "--no-ff", "task/T272-first", "-m", "merge: task/T272-first (PR #10)")
    for i in range(3):
        (seed / f"f{i}.txt").write_text(f"{i}\n", encoding="utf-8")
        g(seed, "add", f"f{i}.txt")
        g(seed, "commit", "-q", "-m", f"later {i}")
    g(seed, "push", "-q", "origin", "HEAD:main")

    shallow = tmp_path / "shallow"
    g(tmp_path, "clone", "-q", "--depth", "1", origin.as_uri(), str(shallow))
    assert g(shallow, "rev-parse", "--is-shallow-repository") == "true"

    r = claim(shallow, "--next", "--bundle", "그림책", "--check")
    out = r.stdout
    assert "얕은 복제본이라" in out
    assert g(shallow, "rev-parse", "--is-shallow-repository") == "false"
    assert "끝 1" in out

    # 여전히 얕으면(--unshallow·--deepen 모두 실패) 새 일을 주지 않고 할 일을 알린다.
    monkeypatch.chdir(shallow)
    monkeypatch.setattr(ct, "is_shallow", lambda: True)
    real_run = subprocess.run

    def fail_fetch(cmd, *args, **kwargs):
        if "fetch" in cmd:
            return subprocess.CompletedProcess(cmd, 1, "", "fatal: dumb http")
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(ct.subprocess, "run", fail_fetch)
    assert ct.main(["--next", "--bundle", "그림책", "--name", "w1"]) == 2
    err = capsys.readouterr().out
    assert "아직 얕은 복제본" in err and "git fetch --unshallow origin" in err
