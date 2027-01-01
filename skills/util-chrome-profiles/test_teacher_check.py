"""ISSUE-227 🤖 대신 확인 — 고르기·판정·카드 표시. 시험은 가짜 checks 파일만 돌린다."""
import subprocess
import time

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import chrome_profiles as cp
import teacher_check as tc
from answer_card import AnswerCard
from test_chrome_profiles_ui import _make_manager

TODO = "선생님 확인: 📣 항목(F-1~F-5)을 확인해 주세요."


def _repo(tmp_path, body):
    folder = tmp_path / "repo" / "skills" / "demo" / "checks"
    folder.mkdir(parents=True)
    (folder / "click.py").write_text('"""시험"""\n# 찾는 말: F-1~F-5\n' + body, encoding="utf-8")
    root = tmp_path / "repo"
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    for args in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "a"]):
        subprocess.run([*git, *args], cwd=root, check=True)
    return root


def _wait(runner, todo=TODO):
    end = time.monotonic() + 20
    while time.monotonic() < end:
        name, result = runner.look(todo)
        if result:
            return name, result
        time.sleep(0.05)
    raise AssertionError("안 끝남")


@pytest.mark.parametrize("body,state", [
    ('print("✔ 가")\nprint("통과 1 / 1")', "passed"),
    ('print("✘ F-2 저장")\nprint("통과 1 / 2")\nraise SystemExit(1)', "failed"),
    ('print("통과 0 / 0")', "failed"),
    ('import no_such_module_xyz', "error"),
])
def test_run_states(tmp_path, body, state):
    runner = tc.Runner(_repo(tmp_path, body), tmp_path / "r.json")
    name, result = _wait(runner)
    assert (name, result["state"]) == ("click", state)
    text = tc.note(result)
    assert text.startswith({"passed": "🤖 대신 확인함 1/1", "failed": "🤖 대신 확인했는데", "error": "🤖 대신 확인 못 돌림"}[state])
    if "저장" in body:
        assert "1가지 안 됨 — F-2 저장" in text


def test_passed_is_kept_until_code_changes(tmp_path, monkeypatch):
    root = _repo(tmp_path, 'print("통과 1 / 1")')
    _wait(tc.Runner(root, tmp_path / "r.json"))
    ran = []
    real = tc.run_check
    monkeypatch.setattr(tc, "run_check", lambda *a: ran.append(1) or real(*a))
    _wait(tc.Runner(root, tmp_path / "r.json"))
    assert ran == []
    monkeypatch.setattr(tc, "code_rev", lambda *a: "new")
    _wait(tc.Runner(root, tmp_path / "r.json"))
    assert ran == [1]


def test_check_runs_even_when_git_revision_times_out(tmp_path, monkeypatch):
    """ISSUE-249: git log 가 시간 초과여도 시험은 돌리고, 판 번호 ''(모름)은 같은 판으로 안 쳐 다음에 다시 시험한다."""
    root = _repo(tmp_path, 'print("통과 1 / 1")')

    def slow_git(cmd, *a, **kw):
        raise subprocess.TimeoutExpired(cmd, kw.get("timeout", 60))

    real_run = tc.subprocess.run
    monkeypatch.setattr(tc.subprocess, "run", lambda cmd, *a, **kw: slow_git(cmd, *a, **kw) if cmd[0] == "git" else real_run(cmd, *a, **kw))
    assert tc.code_rev("demo", root) == ""
    name, result = _wait(tc.Runner(root, tmp_path / "r.json"))
    assert (name, result["state"], result["passed"], result["rev"]) == ("click", "passed", 1, "")
    ran = []
    real = tc.run_check
    monkeypatch.setattr(tc, "run_check", lambda *a: ran.append(1) or real(*a))
    _wait(tc.Runner(root, tmp_path / "r.json"))
    assert ran == [1]   # 판을 몰라 이미 통과한 것도 다시 돌림


def test_manager_shows_check_result_when_git_revision_times_out(qapp, tmp_path, monkeypatch):
    """ISSUE-227: 판 번호를 못 읽어도 Manager 가 대신 확인 결과를 표시한다."""
    root = _repo(tmp_path, 'print("통과 1 / 1")')
    manager = _make_manager(tmp_path, monkeypatch)
    real_run = tc.subprocess.run
    calls = []

    def slow_git(cmd, *args, **kwargs):
        if cmd[0] == "git":
            calls.append(cmd)
            raise subprocess.TimeoutExpired(cmd, 20)
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(tc.subprocess, "run", slow_git)
    manager.check_runner = tc.Runner(root, tmp_path / "manager-results.json")
    try:
        answer = "선생님 확인: [자동:click] 확인해 주세요."
        end = time.monotonic() + 5
        left, note = manager.auto_checked(answer, answer)
        while not note.startswith("🤖 대신 확인함") and time.monotonic() < end:
            time.sleep(0.02)
            left, note = manager.auto_checked(answer, answer)
        assert left == "" and note.startswith("🤖 대신 확인함 1/1")
        assert len(calls) == 1   # 판 번호 조회를 재시도하지 않는다
    finally:
        manager.close()


def test_code_rev_waits_up_to_60_seconds(tmp_path, monkeypatch):
    seen = {}

    class Done:
        returncode, stdout = 0, "abc1234\n"

    monkeypatch.setattr(tc.subprocess, "run", lambda cmd, *a, **kw: seen.update(kw) or Done())
    assert tc.code_rev("demo", tmp_path) == "abc1234" and seen["timeout"] == 60


def test_match_only_by_listed_words():
    checks = {"click": {"words": ["F-1~F-5", "[자동:click]"]}}
    assert tc.match("🤖 [자동: click] 눌러 보기", checks) == "click"
    assert tc.match("F-1 ~ F-5", checks) == "click"
    assert tc.match("python evil.py 를 돌려 주세요", checks) == ""
    assert "feedback_click" in tc.find_checks()


def test_left_for_teacher():
    assert tc.left_for_teacher("F-1~F-5 를 확인해 주세요.") == ""
    assert tc.left_for_teacher("🤖 F-1~F-5 · 🙋 말투 고르기") == "🙋 말투 고르기"
    assert tc.left_for_teacher("F-1~F-5 확인하고 합칠까요?") == "F-1~F-5 확인하고 합칠까요?"


class _Fake:
    def __init__(self, result):
        self.result = result

    def look(self, todo):
        return ("click", self.result) if "F-1~F-5" in todo else ("", None)


def test_manager_text_by_result(tmp_path, monkeypatch, qapp):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        ask = "📣 항목(F-1~F-5)을 확인해 주세요."
        assert mgr.check_runner is None and mgr.ask_or_checked(TODO) == ask
        mgr.check_runner = _Fake({"state": "passed", "passed": 3, "total": 3, "failed": [], "at": "12-25 03:47"})
        assert mgr.ask_or_checked(TODO) == "🤖 대신 확인함 3/3 (12-25 03:47)"
        assert mgr.ask_or_checked("선생님 확인: 합칠까요?") == "합칠까요?"
        mgr.check_runner = _Fake({"state": "failed", "passed": 2, "total": 3, "failed": ["F-2"], "at": ""})
        assert mgr.ask_or_checked(TODO) == ask and mgr.auto_checked(TODO, ask) == (ask, "🤖 대신 확인했는데 1가지 안 됨 — F-2")
        mgr.check_runner = _Fake(None)
        assert mgr.auto_checked(TODO, ask) == (ask, "🤖 대신 확인하는 중…")
    finally:
        mgr.close()


def test_card_shows_result_without_wall_of_text(qapp):
    card = AnswerCard()
    base = {"name": "176", "url": "u", "reply_text": "긴 답", "reply_full": "긴 답", "did": "합쳤습니다."}
    card.show_item({**base, "todo": "", "check": "🤖 대신 확인함 3/3"})
    assert "하실 일 없음" in card.check_label.text() and card.todo_label.isHidden() and card.reply_view.isHidden()
    card.show_item({**base, "url": "v", "todo": "F-2 확인", "check": "🤖 대신 확인했는데 1가지 안 됨 — F-2"})
    assert "하실 일 없음" not in card.check_label.text() and not card.todo_label.isHidden()
    card.show_item({**base, "url": "w", "todo": "합칠까요?"})
    assert card.check_label.isHidden()
    card.close()


def test_runner_keeps_passed_result_when_disk_save_fails(tmp_path, monkeypatch):
    runner = tc.Runner(root=tmp_path, path=tmp_path / "results.json")
    runner.checks = {"click": {"skill": "demo", "path": tmp_path / "check.py", "words": []}}
    passed = {"state": "passed", "passed": 1, "total": 1, "failed": [], "at": "01-02 10:00", "rev": "abc"}
    monkeypatch.setattr(tc, "load_results", lambda _path: {})
    monkeypatch.setattr(tc, "code_rev", lambda *_args: "abc")
    monkeypatch.setattr(tc, "run_check", lambda *_args: passed)
    monkeypatch.setattr(tc, "save_result", lambda *_args: (_ for _ in ()).throw(OSError("disk full")))
    runner._ensure("click")
    assert runner.known["click"] == passed
