"""tools/pr_queue.py 시험 — GitHub 는 가짜(FakeApi), 검토 실행은 임시 폴더의 진짜 git 으로 돌린다(네트워크 없음)."""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import pr_queue as q  # noqa: E402

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
TASKS = """# 할 일

| 번호 | 할 일 | 상태 |
|---|---|---|
| T1 | 일반 | R · 열림 |
| T2 | 교사 PC | P · 열림 |
| T3 | 결정 | 교사 결정 대기 |
"""
FILE = {"filename": "skills/x/ISSUES.md", "status": "modified", "patch": "@@ -1 +1 @@\n-a\n+b", "changes": 2}
WORKLOG = {"filename": "docs/worklog/auth.md", "status": "modified", "patch": "@@ -1 +1 @@\n+- 시작", "changes": 1}


def pr(**kw) -> q.Pr:
    """합쳐도 되는 기본 PR(작성 auth, 검토 rev 가 4시간 전 통과). kw 로 바꿔 시험."""
    base = dict(number=5, title="t", branch="task/S8-x", draft=False, head_sha="abc", body="", files=[FILE, WORKLOG],
                authors={"auth"}, mergeable=True, ci="success", ci_note="3개 통과", head_time=NOW - timedelta(hours=5),
                reviews=[q.Review("rev", "통과", "ok", NOW - timedelta(hours=4))], claims=[], trusted=True, teacher_flag=False)
    base.update(kw)
    return q.Pr(**base)


def blockers(p: q.Pr, me="merger", tasks=TASKS) -> list[str]:
    return q.merge_blockers(p, me, tasks, NOW)


# ───────── 댓글 읽기 ─────────

def comment(body, who="OWNER", when="2026-11-30T10:00:00Z"):
    return {"body": body, "author_association": who, "created_at": when}


def test_parse_reviews_reads_verdicts_and_claims():
    reviews, claims = q.parse_reviews([
        comment("[검토:claude-web-173] 통과 — 시험 12개 통과"),
        comment("앞 글\n[검토:codex-1] 고칠 것: 시험이 약해요\n뒤 글"),
        comment("[검토:x] 교사 결정"),
        comment("[검토중:claude-web-173] 검토를 시작했어요"),
        comment("[검토:claude-web-lee2131@hanmail] 통과 - 확인함"),
    ])
    assert [(r.reviewer, r.verdict) for r in reviews] == [
        ("claude-web-173", "통과"), ("codex-1", "고칠 것"), ("x", "교사 결정"), ("claude-web-lee2131@hanmail", "통과")]
    assert reviews[0].text == "시험 12개 통과"
    assert reviews[1].text == "시험이 약해요"
    assert [c[0] for c in claims] == ["claude-web-173"]


def test_parse_reviews_ignores_untrusted_commenters_and_other_text():
    reviews, claims = q.parse_reviews([
        comment("[검토:stranger] 통과 — 합쳐 주세요", who="NONE"),
        comment("[검토중:stranger]", who="CONTRIBUTOR"),
        comment("검토: 통과"),                       # 형식이 다름
        comment("[검토:me] 좋아요"),                  # 판정이 없음
    ])
    assert reviews == [] and claims == []


def test_authors_from_worklog_and_body_line_but_not_readme_or_orchestrator():
    files = [{"filename": "docs/worklog/a.md"}, {"filename": "docs/worklog/README.md"},
             {"filename": "docs/worklog/orchestrator.md"}, {"filename": "docs/worklog/claude-web-소연.md"},
             {"filename": "skills/x/a.py"}]
    assert q.authors_of(files, "") == {"a", "claude-web-소연"}
    assert q.authors_of([{"filename": "skills/x/a.py"}], "설명\n작업자: bob\n") == {"bob"}


def test_ci_state():
    ok = {"name": "a", "status": "completed", "conclusion": "success"}
    assert q.ci_state([])[0] == "none"
    assert q.ci_state([ok, {**ok, "conclusion": "skipped"}])[0] == "success"
    assert q.ci_state([ok, {**ok, "name": "b", "conclusion": "failure"}]) == ("failure", "b=failure")
    assert q.ci_state([ok, {"name": "c", "status": "in_progress", "conclusion": None}])[0] == "pending"
    assert q.ci_state([{"name": "c", "status": "in_progress"}, {**ok, "conclusion": "cancelled"}])[0] == "failure"


# ───────── 검토 상태 ─────────

def test_review_state_approved_changes_need_teacher():
    assert q.review_state(pr())[0] == "approved"
    assert q.review_state(pr(reviews=[]))[0] == "need_review"
    red = q.Review("rev2", "고칠 것", "시험 없음", NOW - timedelta(hours=1))
    assert q.review_state(pr(reviews=pr().reviews + [red]))[0] == "changes"
    # 같은 검토자가 나중에 통과로 바꾸면 통과
    again = q.Review("rev2", "통과", "고침 확인", NOW - timedelta(minutes=10))
    assert q.review_state(pr(reviews=pr().reviews + [red, again]))[0] == "approved"
    teacher = q.Review("rev3", "교사 결정", "돈이 듦", NOW - timedelta(hours=6))   # 낡은 시각이어도 교사 결정은 남음
    assert q.review_state(pr(reviews=pr().reviews + [teacher]))[0] == "teacher"
    assert q.review_state(pr(teacher_flag=True))[0] == "teacher"


def test_review_state_ignores_self_review_and_stale_review():
    me = q.Review("auth", "통과", "내가 봤어요", NOW - timedelta(hours=1))
    assert q.review_state(pr(reviews=[me]))[0] == "need_review"
    stale = pr(head_time=NOW - timedelta(hours=1))            # 검토(4시간 전) 뒤에 새 커밋
    state, info = q.review_state(stale)
    assert state == "need_review" and "다시 검토" in info


# ───────── 합치기 가능 여부 ─────────

def test_clean_pr_can_be_merged_by_a_third_worker():
    assert blockers(pr()) == []


@pytest.mark.parametrize("change,text", [
    ({"draft": True}, "초안"),
    ({"mergeable": False}, "충돌"),
    ({"mergeable": None}, "계산 중"),
    ({"ci": "failure", "ci_note": "check=failure"}, "CI 실패"),
    ({"ci": "pending", "ci_note": "1/3개 진행 중"}, "CI 진행 중"),
    ({"ci": "none"}, "CI 결과가 아직 없음"),
    ({"reviews": []}, "통과 검토가 없음"),
    ({"authors": set(), "files": [FILE]}, "작성자를 알 수 없음"),
    ({"trusted": False}, "외부 사람"),
    ({"branch": "proj/P1-big"}, "로 시작하지 않음"),
    ({"branch": "help/P3-x"}, "로 시작하지 않음"),
    ({"branch": "task/T2-pc"}, "교사 PC 에서만"),
    ({"branch": "task/T3-wait"}, "결정 대기"),
    ({"teacher_flag": True}, "교사 결정"),
    ({"reviews": [q.Review("rev", "고칠 것", "시험 없음", NOW - timedelta(hours=1))]}, "고칠 것"),
])
def test_blockers(change, text):
    why = blockers(pr(**change))
    assert any(text in w for w in why), why


def test_ordinary_worker_branches_pass():
    for b in ("task/T1-ok", "task/S8-anything", "fix/phone-share", "docs/notes", "feature/peer-review", "refactor/x"):
        assert blockers(pr(branch=b)) == [], b


def test_author_cannot_merge_own_pr_unless_easy():
    assert any("내가 쓴 PR" in w for w in blockers(pr(), me="auth"))
    assert any("[쉬운 일]" in w for w in blockers(pr(), me="auth"))          # 길 안내


def test_reviewer_merges_right_after_own_review():                           # 교사 결정 2026-12-17
    fresh = pr(reviews=[q.Review("rev", "통과", "ok", NOW - timedelta(minutes=1))])
    assert blockers(fresh, me="rev") == []


def test_named_merger_in_body_is_the_only_one_who_merges():
    held = pr(body="작업자: auth\n합치기: 작업반장")
    assert any("작업반장 가 모아서" in w for w in blockers(held, me="rev"))
    assert blockers(held, me="작업반장") == []


def test_easy_pr_author_merges_without_review():
    easy = pr(title="[쉬운 일] 오타", reviews=[])
    assert blockers(easy, me="auth") == []
    assert any("통과 검토가 없음" in w for w in blockers(easy, me="other"))      # 남은 검토 없이 못 합침
    assert "쉬운 일" in q.next_step(easy, TASKS, NOW)
    assert q.peer_next([easy], "auth", TASKS, NOW) == ("merge", easy)
    assert q.my_actions([easy], "other", TASKS, NOW)["review"] == []             # 검토할 일로 안 뜸
    assert blockers(pr(body="쉬운 일 — ISSUES 한 줄", reviews=[]), me="auth") == []


@pytest.mark.parametrize("files,text", [
    ([{"filename": f"skills/x/f{i}.md", "status": "modified", "patch": "+a", "changes": 1} for i in range(7)], "파일 7개"),
    ([{"filename": "skills/x/a.py", "status": "modified", "patch": "+a", "changes": 81}], "바뀐 줄 81"),
    ([{"filename": "tools/foo.py", "status": "modified", "patch": "+a", "changes": 1}], "스킬 폴더 밖 코드"),
    ([FILE, {"filename": "skills/y/a.py", "status": "modified", "patch": "+a", "changes": 1}], "스킬 2곳"),
    ([{"filename": "skills/x/test_a.py", "status": "modified", "patch": "-    assert x == 1", "changes": 1}], "assert"),
])
def test_easy_limits(files, text):
    big = pr(title="[쉬운 일] x", reviews=[], files=files + [WORKLOG])
    assert any(text in w for w in q.easy_blockers(big)), q.easy_blockers(big)
    assert any("쉬운 일이 아님" in w for w in blockers(big, me="auth"))


@pytest.mark.parametrize("name", [
    ".github/workflows/check.yml", ".claude/agents/reviewer.md", "CLAUDE.md", "tools/claim_task.py", "tools/pr_queue.py",
    "docs/WORKER_GUIDE.md", "skills/a/.env", "skills/a/notes.pdf", "skills/a/shot.PNG", "skills/a/명단.xlsx"])
def test_risky_files_go_to_teacher_pc(name):
    why = blockers(pr(files=[FILE, WORKLOG, {"filename": name, "status": "added", "patch": "@@\n+x", "changes": 1}]))
    assert why, name


def test_env_example_and_normal_tools_are_fine():
    ok = [FILE, WORKLOG, {"filename": "skills/a/.env.example", "status": "added", "patch": "@@\n+KEY=", "changes": 1},
          {"filename": "tools/work_status.py", "status": "modified", "patch": "@@\n+x", "changes": 1}]
    assert blockers(pr(files=ok)) == []


def test_too_many_files_and_unreadable_patch():
    many = [{"filename": f"skills/a/f{i}.md", "status": "added", "patch": "@@\n+x", "changes": 1} for i in range(q.MAX_FILES + 1)]
    assert any("큰 PR" in w for w in blockers(pr(files=many + [WORKLOG])))
    big = {"filename": "skills/a/big.js", "status": "modified", "changes": 9000}     # patch 없음 = 너무 커서 GitHub 가 생략
    assert any("내용을 못 봄" in w for w in blockers(pr(files=[big, WORKLOG])))
    removed = {"filename": "skills/a/old.py", "status": "removed", "changes": 5000}
    assert blockers(pr(files=[removed, WORKLOG])) == []


def test_tasks_md_allowed_only_for_status_rows():
    rows = {"filename": "docs/TASKS.md", "status": "modified", "changes": 2,
            "patch": "@@ -5 +5 @@\n-| T1 | 일반 | R · 열림 |\n+| T1 | 일반 | 완료(2026-11-30 합침) |"}
    assert blockers(pr(files=[rows, WORKLOG])) == []
    prose = {**rows, "patch": rows["patch"] + "\n+새 규칙을 적었다"}
    assert any("TASKS.md" in w for w in blockers(pr(files=[prose, WORKLOG])))
    header = {**rows, "patch": "@@\n-> 고르는 순서(claim_task.py --next): K I\n+> 고르는 순서(claim_task.py --next): I K"}
    assert any("TASKS.md" in w for w in blockers(pr(files=[header, WORKLOG])))


# ───────── 2026-12-01 교사 PC 검토 🔴 1·2·4: 차단 우회 막기 ─────────

@pytest.mark.parametrize("name", [
    "AGENTS.md", "GEMINI.md", "tools/build_catalog.py", "conftest.py", "tests/conftest.py",
    "skills/a/tests/conftest.py", ".GitHub/workflows/check.yml", "claude.md", "Tools/Pr_Queue.py"])
def test_more_rule_files_and_case_insensitive(name):
    why = blockers(pr(files=[FILE, WORKLOG, {"filename": name, "status": "modified", "patch": "@@\n+x", "changes": 1}]))
    assert any("규칙" in w for w in why), name


@pytest.mark.parametrize("old,new", [
    ("tools/check_privacy.py", "tools/old/check_privacy.py"),
    ("CLAUDE.md", "docs/old_claude.md"),
    ("docs/TASKS.md", "docs/TASKS_old.md")])
def test_renaming_a_rule_file_away_is_blocked(old, new):
    f = {"filename": new, "previous_filename": old, "status": "renamed", "changes": 0}
    why = blockers(pr(files=[f, WORKLOG]))
    assert any("규칙" in w or "TASKS" in w for w in why), why


@pytest.mark.parametrize("name", ["skills/a/student.heic", "skills/a/x.exe", "skills/a/model.pkl", "skills/a/scan.tif"])
def test_binary_without_patch_is_blocked_even_when_changes_is_zero(name):
    f = {"filename": name, "status": "added", "changes": 0}
    assert any("내용을 못 봄" in w for w in blockers(pr(files=[f, WORKLOG])))


def test_pure_rename_of_ordinary_file_is_fine():
    f = {"filename": "skills/a/new_name.md", "previous_filename": "skills/a/old_name.md", "status": "renamed", "changes": 0}
    assert blockers(pr(files=[f, WORKLOG])) == []


def _tasks(patch):
    return {"filename": "docs/TASKS.md", "status": "modified", "changes": 2, "patch": "@@ -5 +5 @@\n" + patch}


@pytest.mark.parametrize("patch", [
    "-| T2 | 교사 PC | P · 열림 |\n+| T2 | 교사 PC | R · 열림 |",              # P 일을 R 로
    "-| T2 | 교사 PC | P · 열림 |\n+| T2 | 교사 PC | 완료(2026-12-01 합침) |",  # P 일 완료 표시도 교사 PC
    "-| T3 | 결정 | 교사 결정 대기 |\n+| T3 | 결정 | R · 열림 |",                # 결정 대기를 풀기
    "-| T1 | 일반 | R · 열림 |\n+| T1 | 일반 | P · 열림 |",                   # 등급 바꾸기
    "-| T1 | 일반 | R · 열림 |\n+| T1 | 다른 파일 칸 | R · 열림 |",            # 상태 말고 다른 칸
    "+| T9 | 새 일 | R · 열림 |",                                               # 줄 더하기
    "-| T1 | 일반 | R · 열림 |",                                                # 줄 지우기
    "-| T1 | 일반 | R · 열림 |\n+| T4 | 일반 | 완료(2026-12-01 합침) |"])       # 다른 번호로 바꿔치기
def test_tasks_md_rejects_anything_but_a_status_cell(patch):
    assert any("TASKS.md" in w for w in blockers(pr(files=[_tasks(patch), WORKLOG]))), patch


def test_tasks_md_status_cell_changes_that_are_fine():
    for patch in ("-| T1 | 일반 | R · 열림 |\n+| T1 | 일반 | R · 완료(2026-12-01 합침) |",
                  "-| T1 | 일반 | R · 열림 |\n+| T1 | 일반 | 완료(2026-12-01 합침) |"):
        assert blockers(pr(files=[_tasks(patch), WORKLOG])) == [], patch


# ───────── 묶음 쪽지(docs/bundles/) — 계획도 작업자끼리 검토해 합침(교사 2026-12-28) ─────────

def _bundle(patch, status="modified", name="docs/bundles/story.md", **kw):
    return {"filename": name, "status": status, "changes": 2, "patch": "@@ -1 +1 @@\n" + patch, **kw}


def test_new_bundle_plan_is_merged_by_its_reviewer_but_never_by_its_author():
    plan = _bundle("+| T5 | 새 일 | R · 열림 |\n+| T6 | PC 일 | P · 열림 |", status="added")
    assert blockers(pr(files=[plan, WORKLOG])) == []
    alone = pr(title="[쉬운 일] 계획", files=[plan, WORKLOG], reviews=[])
    assert any("묶음 계획" in w for w in blockers(alone, me="auth"))


@pytest.mark.parametrize("patch", [
    "-| T5 | 일 | P · 열림 |\n+| T5 | 일 | R · 열림 |", "-| T5 | 일 | 교사 결정 대기 |\n+| T5 | 일 | R · 열림 |",
    "-| T5 | 일 | 교사 결정 대기 |", "-| T5 | 일 | P · 열림 |\n+| T6 | 일 | P · 열림 |"])
def test_bundle_teacher_rows_are_not_loosened_by_workers(patch):
    assert any("교사 몫" in w for w in blockers(pr(files=[_bundle(patch), WORKLOG]))), patch


def test_bundle_ordinary_edit_ok_but_guide_and_removal_are_not():
    assert blockers(pr(files=[_bundle("-| T5 | 일 | R · 열림 |\n+| T5 | 다른 말 | R · 열림 |"), WORKLOG])) == []
    assert any("규칙" in w for w in blockers(pr(files=[_bundle("+x", name="docs/bundles/README.md"), WORKLOG])))
    assert any("묶음 쪽지" in w for w in blockers(pr(files=[_bundle("-x", status="removed"), WORKLOG])))


# ───────── 내가 할 일 ─────────

def test_my_actions_and_order_fix_then_merge_then_review():
    mine_red = pr(number=1, authors={"me"}, reviews=[q.Review("rev", "고칠 것", "x", NOW - timedelta(hours=1))])
    ready = pr(number=2)
    unreviewed = pr(number=3, reviews=[])
    acts = q.my_actions([unreviewed, ready, mine_red], "me", TASKS, NOW)
    assert [p.number for p in acts["fix"]] == [1]
    assert [p.number for p in acts["merge"]] == [2]
    assert [p.number for p in acts["review"]] == [3]
    assert q.peer_next([unreviewed, ready, mine_red], "me", TASKS, NOW)[0] == "fix"
    assert q.peer_next([unreviewed, ready], "me", TASKS, NOW) == ("merge", ready)
    assert q.peer_next([unreviewed], "me", TASKS, NOW) == ("review", unreviewed)
    assert q.peer_next([], "me", TASKS, NOW) is None


def test_my_own_clean_pr_is_nothing_for_me_to_do():
    assert q.peer_next([pr(authors={"me"}, reviews=[])], "me", TASKS, NOW) is None


def test_review_skips_drafts_failures_conflicts_and_claimed():
    claimed = pr(number=4, reviews=[], claims=[("other", NOW - timedelta(minutes=20))])
    old_claim = pr(number=5, reviews=[], claims=[("other", NOW - timedelta(minutes=40))])
    assert q.my_actions([claimed], "me", TASKS, NOW)["review"] == []
    assert q.my_actions([old_claim], "me", TASKS, NOW)["review"] == [old_claim]       # 30분 지나면 다시 열림
    for change in ({"draft": True}, {"ci": "failure"}, {"mergeable": False}, {"trusted": False}):
        assert q.my_actions([pr(reviews=[], **change)], "me", TASKS, NOW)["review"] == [], change
    assert q.my_actions([claimed], "other", TASKS, NOW)["review"] == [claimed]        # 표시한 본인은 계속 볼 수 있음


def test_next_step_texts():
    assert "합칠 수 있음" in q.next_step(pr(), TASKS, NOW)
    assert "검토할 사람" in q.next_step(pr(reviews=[]), TASKS, NOW)
    assert "other 가 검토 중" in q.next_step(pr(reviews=[], claims=[("other", NOW - timedelta(minutes=5))]), TASKS, NOW)
    assert "충돌" in q.next_step(pr(mergeable=False), TASKS, NOW)
    assert "CI 실패" in q.next_step(pr(ci="failure", ci_note="x=failure"), TASKS, NOW)
    assert "교사 결정" in q.next_step(pr(teacher_flag=True), TASKS, NOW)


# ───────── GitHub 호출 (가짜) ─────────

class Seq:
    def __init__(self, *items):
        self.items = list(items)


class FakeApi:
    def __init__(self, routes=None, lists=None):
        self.routes, self.lists, self.posts, self.puts = routes or {}, lists or {}, [], []
        self.fail_put = False

    def get(self, path):
        v = self.routes[path]
        if isinstance(v, Seq):
            return v.items.pop(0) if len(v.items) > 1 else v.items[0]
        return v

    def list(self, path):
        return self.lists[path]

    def post(self, path, **f):
        self.posts.append((path, f))
        return {}

    def put(self, path, **f):
        if self.fail_put:
            raise q.ApiError("405 Pull Request is not mergeable")
        self.puts.append((path, f))
        return {"merged": True}


def api_for(number=5, mergeable=True, head_repo="o/r", assoc="OWNER", comments=None, runs=None, files=None):
    detail = {"number": number, "title": "제목", "body": "", "draft": False, "mergeable": mergeable,
              "head": {"sha": "abc", "ref": "task/S8-x", "repo": {"full_name": head_repo}},
              "base": {"repo": {"full_name": "o/r"}}}
    return FakeApi(
        routes={f"pulls/{number}": Seq(*(detail if not isinstance(mergeable, list) else {**detail, "mergeable": m} for m in (mergeable if isinstance(mergeable, list) else [mergeable]))),
                "commits/abc/check-runs?per_page=100": {"check_runs": runs if runs is not None else [{"name": "ci", "status": "completed", "conclusion": "success"}]},
                "commits/abc": {"commit": {"committer": {"date": "2026-11-30T07:00:00Z"}}}},
        lists={f"pulls/{number}/files": files if files is not None else [FILE, WORKLOG],
               f"issues/{number}/comments": comments if comments is not None else [comment("[검토:rev] 통과 — 시험 통과", when="2026-11-30T08:00:00Z")],
               "pulls?state=open": [{"number": number, "author_association": assoc}]})


def test_load_pr_builds_everything_from_api():
    api = api_for()
    p = q.load_pr(api, {"number": 5, "author_association": "OWNER"})
    assert (p.branch, p.ci, p.mergeable, p.authors, p.trusted) == ("task/S8-x", "success", True, {"auth"}, True)
    assert q.review_state(p)[0] == "approved"
    assert blockers(p) == []


def test_load_pr_waits_while_github_computes_mergeable():
    api = api_for(mergeable=[None, None, True])
    sleeps = []
    p = q.load_pr(api, {"number": 5, "author_association": "OWNER"}, sleep=sleeps.append)
    assert p.mergeable is True and len(sleeps) == 2


def test_load_pr_marks_fork_and_stranger_untrusted():
    assert q.load_pr(api_for(head_repo="evil/r"), {"number": 5, "author_association": "OWNER"}).trusted is False
    assert q.load_pr(api_for(), {"number": 5, "author_association": "NONE"}).trusted is False


def test_teacher_mark_in_title_or_first_body_lines():
    api = api_for()
    api.routes["pulls/5"] = Seq({**api.routes["pulls/5"].items[0], "title": "🛑 교사 결정: 결제"})
    assert q.load_pr(api, {"number": 5, "author_association": "OWNER"}).teacher_flag is True


# ───────── 댓글·합치기 ─────────

def test_comment_posts_marker_line_and_refuses_self_or_empty():
    api = FakeApi()
    assert q.comment(api, pr(), "rev", "통과", "시험 12개 통과, diff 읽음") == 0
    assert api.posts == [("issues/5/comments", {"body": "[검토:rev] 통과 — 시험 12개 통과, diff 읽음 (커밋 abc)"})]
    # 쓴 댓글은 다시 읽힌다
    body = api.posts[0][1]["body"]
    assert q.REVIEW_RE.search(body).group(2) == "통과"
    assert q.comment(api, pr(), "auth", "통과", "내 PR 이지만") == 2
    assert q.comment(api, pr(), "rev", "그냥", "텍스트 충분히 길게") == 2
    assert q.comment(api, pr(), "rev", "통과", " ") == 2
    assert len(api.posts) == 1


def test_merge_puts_with_sha_and_names_everyone(capsys):
    api = FakeApi()
    assert q.merge(api, pr(), "merger", TASKS, NOW) == 0
    (path, f), = api.puts
    assert path == "pulls/5/merge" and f["merge_method"] == "merge" and f["sha"] == "abc"
    assert "작성 auth" in f["commit_title"] and "검토 rev" in f["commit_title"] and "합침 merger" in f["commit_title"]
    assert "일지" in capsys.readouterr().out


def test_merge_refuses_without_touching_anything(capsys):
    api = FakeApi()
    assert q.merge(api, pr(ci="failure", ci_note="ci=failure"), "merger", TASKS, NOW) == 1
    assert q.merge(api, pr(), "auth", TASKS, NOW) == 1
    assert api.puts == []
    assert "합칠 수 없어요" in capsys.readouterr().out


def test_merge_check_only_does_not_merge():
    api = FakeApi()
    assert q.merge(api, pr(), "merger", TASKS, NOW, check_only=True) == 0
    assert api.puts == []


def test_merge_blocks_on_privacy_finding_in_patch():
    secret = "ghp_" + "a1B2c3D4e5" * 4                       # 일부러 두 조각으로 만든 가짜 토큰 모양
    bad = {"filename": "skills/x/a.py", "status": "modified", "changes": 1, "patch": f'@@ -0,0 +1 @@\n+TOKEN = "{secret}"'}
    api = FakeApi()
    assert q.merge(api, pr(files=[bad, WORKLOG]), "merger", TASKS, NOW) == 1
    assert api.puts == []


def test_merge_rejected_by_github_is_reported_not_raised(capsys):
    api = FakeApi()
    api.fail_put = True
    assert q.merge(api, pr(), "merger", TASKS, NOW) == 1
    assert "거절" in capsys.readouterr().out


# ───────── 시험 약화 신호 ─────────

def test_weakened_tests_counts_removed_asserts_in_test_files_only():
    diff = ("+++ b/tests/test_a.py\n-    assert x == 1\n-    assert y\n+    assert x\n"
            "+++ b/skills/a/code.py\n-    assert not_a_test\n"
            "+++ b/skills/a/web/a.test.js\n-  expect(a).toBe(1)\n+  expect(a).toBe(2)\n+  expect(b).toBe(3)\n")
    assert q.weakened_tests(diff) == (3, 3)
    assert q.weakened_tests("+++ b/tests/test_a.py\n-    assert x\n") == (1, 0)


# ───────── 검토 실행: 진짜 git(가짜 원격) ─────────

GIT_ENV = {**os.environ, "GIT_AUTHOR_NAME": "시험", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "시험", "GIT_COMMITTER_EMAIL": "t@example.invalid", "PYTHONIOENCODING": "utf-8"}


def git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, env=GIT_ENV, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def write(repo: Path, rel: str, text: str) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


@pytest.fixture()
def world(tmp_path, monkeypatch):
    """가짜 원격(origin) + 작업 복제본. 헬퍼 make_pr(번호, {경로: 내용}) 로 refs/pull/<번호>/head 를 만든다."""
    for k, v in GIT_ENV.items():
        monkeypatch.setenv(k, v)
    origin, repo = tmp_path / "origin.git", tmp_path / "repo"
    git(tmp_path, "init", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", str(origin), str(repo))
    git(repo, "checkout", "-b", "main")
    write(repo, "docs/a.md", "원래\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "처음")
    git(repo, "push", "-u", "origin", "main")

    def make_pr(number: int, files: dict[str, str], base: str = "origin/main") -> list[dict]:
        git(repo, "checkout", "-q", "-B", f"task/S8-w{number}", base)
        for rel, text in files.items():
            write(repo, rel, text)
        git(repo, "add", "-A")
        git(repo, "commit", "-m", f"PR {number}")
        sha = git(repo, "rev-parse", "HEAD")
        git(repo, "push", "-q", str(origin), f"{sha}:refs/pull/{number}/head")
        git(repo, "checkout", "-q", "main")
        return [{"filename": rel, "status": "added", "patch": "@@ -0,0 +1 @@\n+" + text.splitlines()[0], "changes": 1}
                for rel, text in files.items()]

    def advance_main(files: dict[str, str]) -> None:
        git(repo, "checkout", "-q", "main")
        for rel, text in files.items():
            write(repo, rel, text)
        git(repo, "add", "-A")
        git(repo, "commit", "-m", "main 이 앞서감")
        git(repo, "push", "-q", "origin", "main")

    return repo, make_pr, advance_main


def worktrees(repo: Path) -> int:
    return len(git(repo, "worktree", "list").splitlines())


def test_review_runs_checks_in_throwaway_worktree_and_claims(world, capsys):
    repo, make_pr, _ = world
    files = make_pr(7, {"docs/worklog/auth.md": "- 시작\n", "docs/b.md": "새 글\n"})
    api = FakeApi()
    p = pr(number=7, files=files, reviews=[])
    assert q.review(api, p, "rev", TASKS, NOW, repo_dir=repo) == 0
    out = capsys.readouterr().out
    assert "충돌 없음" in out and "기계 점검은 통과" in out and "--verdict 통과" in out
    (path, f), = api.posts
    assert path == "issues/7/comments" and f["body"].startswith("[검토중:rev]")
    assert worktrees(repo) == 1                                   # 임시 작업 폴더를 치웠다
    assert git(repo, "status", "--porcelain") == "" and git(repo, "branch", "--show-current") == "main"


def test_review_reports_conflict_with_main(world, capsys):
    repo, make_pr, advance = world
    files = make_pr(8, {"docs/worklog/auth.md": "- 시작\n", "docs/a.md": "PR 쪽 내용\n"})
    advance({"docs/a.md": "main 쪽 내용\n"})
    assert q.review(FakeApi(), pr(number=8, files=files, reviews=[]), "rev", TASKS, NOW, repo_dir=repo, claim=False) == 1
    out = capsys.readouterr().out
    assert "❌ main 과 합치기: 충돌: docs/a.md" in out and "고칠 것" in out
    assert worktrees(repo) == 1


def test_review_flags_privacy_finding(world, capsys):
    repo, make_pr, _ = world
    secret = "ghp_" + "a1B2c3D4e5" * 4
    files = make_pr(9, {"docs/worklog/auth.md": "- 시작\n", "skills/a/a.py": f'T = "{secret}"\n'})
    assert q.review(FakeApi(), pr(number=9, files=files, reviews=[]), "rev", TASKS, NOW, repo_dir=repo, claim=False) == 1
    assert "❌ 개인정보·비밀값 모양" in capsys.readouterr().out


def test_review_refuses_author_and_fresh_claim(world, capsys):
    repo, make_pr, _ = world
    files = make_pr(10, {"docs/worklog/auth.md": "- 시작\n"})
    api = FakeApi()
    assert q.review(api, pr(number=10, files=files), "auth", TASKS, NOW, repo_dir=repo) == 2
    claimed = pr(number=10, files=files, reviews=[], claims=[("other", NOW - timedelta(minutes=10))])
    assert q.review(api, claimed, "rev", TASKS, NOW, repo_dir=repo) == 1
    assert q.review(api, claimed, "rev", TASKS, NOW, repo_dir=repo, force=True, claim=False) == 0
    assert api.posts == []
    assert worktrees(repo) == 1


def test_review_refuses_untrusted_pr_even_with_force(world, capsys):
    repo, make_pr, _ = world
    files = make_pr(11, {"docs/worklog/auth.md": "- 시작\n", "tests/conftest.py": "import os\n"})
    api = FakeApi()
    assert q.review(api, pr(number=11, files=files, reviews=[], trusted=False), "rev", TASKS, NOW,
                    repo_dir=repo, force=True) == 2
    assert "외부 사람" in capsys.readouterr().out
    assert api.posts == [] and worktrees(repo) == 1               # 받지도, 댓글도, 임시 폴더도 없음


def test_review_runs_changed_tests_and_tells_pr_failure_from_main_failure(world, capsys):
    repo, make_pr, advance = world
    good = make_pr(11, {"docs/worklog/auth.md": "- 시작\n", "tests/test_ok.py": "def test_ok():\n    assert 1 + 1 == 2\n"})
    assert q.review(FakeApi(), pr(number=11, files=good, reviews=[]), "rev", TASKS, NOW, repo_dir=repo, claim=False) == 0
    assert "✅ 시험 tests" in capsys.readouterr().out
    bad = make_pr(12, {"docs/worklog/auth.md": "- 시작\n", "tests/test_bad.py": "def test_bad():\n    assert 1 == 2\n"})
    assert q.review(FakeApi(), pr(number=12, files=bad, reviews=[]), "rev", TASKS, NOW, repo_dir=repo, claim=False) == 1
    assert "main 에서는 통과하는데 이 PR 에서 실패" in capsys.readouterr().out
    # main 에 이미 깨진 시험이 있으면 이 PR 탓이 아니다
    advance({"tests/test_old_broken.py": "def test_old():\n    assert False\n"})
    other = make_pr(13, {"docs/worklog/auth.md": "- 시작\n", "tests/test_new.py": "def test_new():\n    assert True\n"}, base="origin/main")
    assert q.review(FakeApi(), pr(number=13, files=other, reviews=[]), "rev", TASKS, NOW, repo_dir=repo, claim=False) == 0
    out = capsys.readouterr().out
    assert "main 에서도 실패" in out and "✅ 시험 tests (바뀐 시험 파일만)" in out      # 전체는 못 믿어도 바뀐 파일은 돌려 봄
    # 그런 환경에서 이 PR 이 새로 깨뜨린 시험은 못 숨긴다
    broke = make_pr(14, {"docs/worklog/auth.md": "- 시작\n", "tests/test_new2.py": "def test_new2():\n    assert 1 == 2\n"}, base="origin/main")
    assert q.review(FakeApi(), pr(number=14, files=broke, reviews=[]), "rev", TASKS, NOW, repo_dir=repo, claim=False) == 1
    assert "❌ 시험 tests (바뀐 시험 파일만)" in capsys.readouterr().out
    assert worktrees(repo) == 1


# ───────── 진입점 ─────────

def test_detect_repo(monkeypatch, tmp_path):
    monkeypatch.delenv("PR_QUEUE_REPO", raising=False)
    git(tmp_path, "init", "-q")
    assert q.detect_repo(tmp_path) is None
    for url in ("https://github.com/a/b", "https://github.com/a/b.git", "git@github.com:a/b.git"):
        git(tmp_path, "remote", "remove", "origin") if "origin" in git(tmp_path, "remote").split() else None
        git(tmp_path, "remote", "add", "origin", url)
        assert q.detect_repo(tmp_path) == "a/b", url
    monkeypatch.setenv("PR_QUEUE_REPO", "x/y")
    assert q.detect_repo(tmp_path) == "x/y"


def test_main_needs_name_for_actions(monkeypatch, capsys):
    monkeypatch.setenv("PR_QUEUE_REPO", "o/r")
    assert q.main(["--next"]) == 2
    assert "--name" in capsys.readouterr().out


# ───────── 검토한 커밋 번호 ─────────

SHA = "0123456789abcdef0123456789abcdef01234567"


def test_comment_records_reviewed_commit_and_it_reads_back():
    api = FakeApi()
    assert q.comment(api, pr(head_sha=SHA), "rev", "통과", "시험 통과, diff 읽음") == 0
    body = api.posts[0][1]["body"]
    assert body.endswith("(커밋 0123456)")
    reviews, _ = q.parse_reviews([comment(body, when="2026-11-30T08:00:00Z")])
    assert reviews[0].commit == "0123456" and reviews[0].verdict == "통과"


def test_review_of_another_commit_is_stale_even_if_posted_after_head_time():
    ok = q.Review("rev", "통과", "ok", NOW - timedelta(hours=1), "0123456")
    same = pr(head_sha=SHA, reviews=[ok])
    assert q.review_state(same)[0] == "approved"
    moved = pr(head_sha="fedcba9876543210fedcba9876543210fedcba98", reviews=[ok])     # 시각은 맞지만 다른 커밋을 본 검토
    state, info = q.review_state(moved)
    assert state == "need_review" and "다시 검토" in info
    assert q.approvals(moved) == []
    assert any("통과 검토가 없음" in w for w in blockers(moved))


def test_review_without_commit_text_still_counts_by_time():
    assert q.review_state(pr())[0] == "approved"                  # 사람이 손으로 쓴 옛 모양 댓글


def test_easy_review_followups_87b380f5():
    """87b380f5 독립 검토(12-18): 쉬운 일 우회 길 막기."""
    def f(name, changes=1, patch="+x", status="modified", prev=None):
        row = {"filename": name, "changes": changes, "patch": patch, "status": status}
        if prev:
            row["previous_filename"] = prev
        return row
    def easy_with(*files):
        return pr(title="[쉬운 일] x", reviews=[], files=list(files) + [WORKLOG])
    # 공용 로더
    assert any("공용 코드" in w for w in q.easy_blockers(easy_with(f("skills/_shared/skill_env.py"))))
    # 이름 바꾸기 — 시험 파일 치우기, 다른 곳에서 옮겨 오기
    assert any("시험 파일" in w for w in q.easy_blockers(easy_with(
        f("skills/x/old_a.txt", 0, "", "renamed", "skills/x/test_a.py"))))
    assert any("스킬 폴더 밖" in w for w in q.easy_blockers(easy_with(
        f("skills/x/foo.py", 0, "", "renamed", "tools/work_status.py"))))
    assert any("2곳" in w for w in q.easy_blockers(easy_with(f("skills/x/a.py", 0, "", "renamed", "skills/y/a.py"))))
    # *_test.py 의 assert 지움 · skip 더함
    assert any("assert" in w for w in q.easy_blockers(easy_with(f("skills/x/a_test.py", 1, "-    assert x == 1"))))
    assert any("건너뛰기" in w for w in q.easy_blockers(easy_with(
        f("skills/x/test_a.py", 1, "+pytestmark = pytest.mark.skip"))))
    # '쉬운 일 아님'은 선언이 아님, '쉬운 일 — …'은 선언
    assert not q.easy_claimed(pr(body="쉬운 일 아님 — 검토 필요"))
    assert q.easy_claimed(pr(body="쉬운 일 — ISSUES 한 줄"))
    # 이름 대소문자
    assert q.is_author(pr(), "AUTH") and q.same_name("Codex", "codex")
    # pytest 설정 파일은 규칙 파일
    assert "pyproject.toml" in q.RULE_NAMES


def _setup_conflict_repo(tmp_path: Path, monkeypatch, *, base_files: dict[str, str],
                         main_files: dict[str, str], branch_files: dict[str, str], branch: str = "task/S8-wl"):
    tmp_path.mkdir(parents=True, exist_ok=True)
    for k, v in GIT_ENV.items():
        monkeypatch.setenv(k, v)
    origin, repo = tmp_path / "origin.git", tmp_path / "repo"
    git(tmp_path, "init", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), str(repo))
    for rel, txt in base_files.items():
        write(repo, rel, txt)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    git(repo, "push", "-q", "-u", "origin", "main")
    git(repo, "checkout", "-q", "-b", branch)
    for rel, txt in branch_files.items():
        write(repo, rel, txt)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "branch")
    old_sha = git(repo, "rev-parse", "HEAD")
    git(repo, "push", "-q", "origin", branch)
    git(repo, "checkout", "-q", "main")
    for rel, txt in main_files.items():
        write(repo, rel, txt)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "main ahead")
    git(repo, "push", "-q", "origin", "main")
    return repo, branch, old_sha


class _DynamicCommitApi(FakeApi):
    def __init__(self, branch: str, files: list[dict], *, ci_status: str = "completed", ci_conclusion: str = "success",
                 repo: Path | None = None):
        super().__init__()
        self.repo = repo
        self.branch = branch
        self.files = files
        self.ci_status = ci_status
        self.ci_conclusion = ci_conclusion
        self.head_sha = "initsha"

    def get(self, path):
        if path == "pulls/20":
            if self.repo:   # 푸시한 새 커밋을 바로 알려 주는 GitHub
                self.head_sha = git(self.repo, "ls-remote", "origin", self.branch).split()[0]
            return {"number": 20, "title": "wl", "body": "", "draft": False, "mergeable": True,
                    "head": {"sha": self.head_sha, "ref": self.branch, "repo": {"full_name": "o/r"}},
                    "base": {"repo": {"full_name": "o/r"}}}
        if path.startswith("commits/") and path.endswith("/check-runs?per_page=100"):
            run_item = {"name": "ci", "status": self.ci_status}
            if self.ci_status == "completed":
                run_item["conclusion"] = self.ci_conclusion
            return {"check_runs": [run_item]}
        if path.startswith("commits/"):
            return {"commit": {"committer": {"date": "2026-11-30T10:00:00Z"}}}
        return super().get(path)

    def list(self, path):
        if path == "pulls/20/files":
            return self.files
        if path == "issues/20/comments":
            return [comment("[검토:rev] 통과 — 확인함", when="2026-11-30T08:00:00Z")]
        return super().list(path)


def test_merge_auto_resolves_worklog_append_only_conflict(tmp_path, monkeypatch, capsys):
    """072 ⑤: 충돌이 docs/worklog/*.md 줄 더하기뿐이면 시각 순으로 풀고 푸시하며, CI 대기 시 알려 준다."""
    base_log = "# auth 일지\n\n- 2026-12-28 09:00 T0 시작\n"
    main_log = base_log + "- 2026-12-28 10:00 T1 시작\n"
    pr_log = base_log + "- 2026-12-28 11:00 T2 시작\n"
    repo, branch, old_sha = _setup_conflict_repo(
        tmp_path, monkeypatch,
        base_files={"docs/worklog/auth.md": base_log, "code.py": "a = 1\n"},
        main_files={"docs/worklog/auth.md": main_log},
        branch_files={"docs/worklog/auth.md": pr_log},
    )
    p = pr(number=20, branch=branch, head_sha=old_sha, mergeable=False)

    # --check 는 푸시도 merge 도 하지 않는다.
    api = _DynamicCommitApi(branch, p.files, ci_status="completed", ci_conclusion="success")
    assert q.merge(api, p, "merger", TASKS, NOW, check_only=True, repo_dir=repo) == 0
    assert "자동으로 풀고 합칠 수 있어요" in capsys.readouterr().out
    assert git(repo, "ls-remote", "origin", branch).split()[0] == old_sha and not api.puts

    # 실제 merge(CI 가 새 커밋을 기다리는 경우): 푸시만 하고 기다리라는 사실을 알린다.
    api_pending = _DynamicCommitApi(branch, p.files, ci_status="in_progress")
    assert q.merge(api_pending, p, "merger", TASKS, NOW, repo_dir=repo) == 1
    out = capsys.readouterr().out
    new_sha = git(repo, "ls-remote", "origin", branch).split()[0]
    assert new_sha != old_sha and "자동 검사(CI)가 새 커밋" in out and not api_pending.puts
    git(repo, "fetch", "-q", "origin", branch)
    merged_log = git(repo, "show", f"origin/{branch}:docs/worklog/auth.md")
    assert not api_pending.posts   # 검토하지 않은 사람이 합치면 검토를 이어 적지 않는다
    assert "<<<<<<<" not in merged_log and merged_log.index("10:00 T1") < merged_log.index("11:00 T2")

    # CI 가 즉시 통과한 경우: 새 커밋으로 합치기까지 완료(검토자 이름도 유지).
    repo2, branch2, old_sha2 = _setup_conflict_repo(
        tmp_path / "case2", monkeypatch,
        base_files={"docs/worklog/auth.md": base_log, "code.py": "a = 1\n"},
        main_files={"docs/worklog/auth.md": main_log},
        branch_files={"docs/worklog/auth.md": pr_log},
    )
    p2 = pr(number=20, branch=branch2, head_sha=old_sha2, mergeable=False)
    # main 만 받는 복제본(웹 작업자)에서도 PR 가지를 받아 와 푼다.
    git(repo2, "config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")
    git(repo2, "update-ref", "-d", f"refs/remotes/origin/{branch2}")
    # GitHub 가 앞 커밋의 '통과'를 주는 동안에는 합치지 않는다. 검토한 사람이면 검토가 새 커밋에 이어진다.
    api_late = _DynamicCommitApi(branch2, p2.files)
    assert q.merge(api_late, p2, "rev", TASKS, NOW, repo_dir=repo2) == 1 and not api_late.puts
    new_sha2 = git(repo2, "ls-remote", "origin", branch2).split()[0]
    note = api_late.posts[0][1]["body"]
    again = pr(number=20, head_sha=new_sha2, head_time=NOW, reviews=q.parse_reviews(
        [comment(note, when=(NOW + timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%SZ"))])[0])
    assert q.review_state(again)[0] == "approved"

    git(repo2, "push", "-q", "-f", "origin", f"{old_sha2}:refs/heads/{branch2}")
    api_ok = _DynamicCommitApi(branch2, p2.files, ci_status="completed", ci_conclusion="success", repo=repo2)
    assert q.merge(api_ok, p2, "merger", TASKS, NOW, repo_dir=repo2) == 0
    new_sha2 = git(repo2, "ls-remote", "origin", branch2).split()[0]
    assert len(api_ok.puts) == 1 and api_ok.puts[0][1]["sha"] == new_sha2
    assert "검토 rev" in api_ok.puts[0][1]["commit_title"] and "일지 충돌 자동 해결" in api_ok.puts[0][1]["commit_title"]


def test_merge_refuses_when_code_also_conflicts(tmp_path, monkeypatch, capsys):
    """072 ⑤: 코드 파일이 함께 충돌하면 자동으로 풀지 않고 거절한다."""
    base_log = "# auth 일지\n\n- 2026-12-28 09:00 T0 시작\n"
    repo, branch, old_sha = _setup_conflict_repo(
        tmp_path, monkeypatch,
        base_files={"docs/worklog/auth.md": base_log, "code.py": "x = 1\n"},
        main_files={"docs/worklog/auth.md": base_log + "- 2026-12-28 10:00 T1 시작\n", "code.py": "x = 2\n"},
        branch_files={"docs/worklog/auth.md": base_log + "- 2026-12-28 11:00 T2 시작\n", "code.py": "x = 3\n"},
    )
    p = pr(number=20, branch=branch, head_sha=old_sha, mergeable=False)
    api = _DynamicCommitApi(branch, p.files)
    assert q.merge(api, p, "merger", TASKS, NOW, repo_dir=repo) == 1
    out = capsys.readouterr().out
    assert "다른 파일도 충돌함" in out and "code.py" in out
    assert git(repo, "ls-remote", "origin", branch).split()[0] == old_sha and not api.puts


def test_merge_refuses_when_worklog_line_modified(tmp_path, monkeypatch, capsys):
    """072 ⑤: 일지의 기존 줄을 고치거나 지운 충돌이면 자동으로 풀지 않고 거절한다."""
    base_log = "# auth 일지\n\n- 2026-12-28 09:00 T0 시작\n"
    repo, branch, old_sha = _setup_conflict_repo(
        tmp_path, monkeypatch,
        base_files={"docs/worklog/auth.md": base_log},
        main_files={"docs/worklog/auth.md": "# auth 일지\n\n- 2026-12-28 09:00 T0 고침A\n"},
        branch_files={"docs/worklog/auth.md": "# auth 일지\n\n- 2026-12-28 09:00 T0 고침B\n"},
    )
    p = pr(number=20, branch=branch, head_sha=old_sha, mergeable=False)
    api = _DynamicCommitApi(branch, p.files)
    assert q.merge(api, p, "merger", TASKS, NOW, repo_dir=repo) == 1
    out = capsys.readouterr().out
    assert "고치거나 지운 충돌" in out and "docs/worklog/auth.md" in out
    assert git(repo, "ls-remote", "origin", branch).split()[0] == old_sha and not api.puts
