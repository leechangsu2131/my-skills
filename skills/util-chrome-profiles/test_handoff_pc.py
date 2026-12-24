"""ISSUE-242 이 PC 에서 이어받기 — 글은 166 의 실제 답(12-25)."""
import subprocess

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import chrome_profiles as cp
import handoff_pc as hp
from answer_card import AnswerCard
from PySide6.QtWidgets import QDialog
from test_chrome_profiles_ui import _make_manager, qapp  # noqa: F401
from test_trial import _Dialog

TEXT = """https://gitlab.com/changsu423/homepage 저장소를 받아서 main 의 docs/WORKER_GUIDE.md 를 먼저 읽고 따라 줘.
T177(내 그림 도장)을 claude-web-166 에게서 이어받아. 가지는 task/T177-image-stamp 이고, 일지는 docs/worklog/claude-web-166-T177.md 야.
서버 함수 배포는 하기 전에 나에게 물어봐."""
FULL = f"""아래 글을 붙여 넣습니다.
```
{TEXT}
```
사용자가 결정하거나 해줄 일:
• Code 탭에서 위 글로 시작해 주세요."""


def test_find_only_handoff_text():
    assert hp.find(FULL) == {"text": TEXT, "branch": "task/T177-image-stamp", "task": "T177"}
    assert hp.find("```\ngit switch main\npython -X utf8 dart_deep.py --selftest\n```") is None
    assert hp.find("이어받아 주세요 task/T1-x") is None                    # 상자가 없음
    assert hp.find("```\n// 이어받은 값\nlet a = 1\n```") is None           # 어느 저장소인지 없음


def test_prompt_puts_our_limits_first():
    job = {"id": "20261225-081500", "label": "166", "folder": "C:/w/HomePage-wt-T177", **hp.find(FULL)}
    text = hp.build_prompt(job)
    assert text.index("커밋·push") < text.index("이어받을 일") < text.index("T177(내 그림 도장)") and "서버 배포" in text and "[결과] 실패" in text


def _repo(tmp_path):
    def git(*a, cwd):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True, capture_output=True)
    origin, repo = tmp_path / "origin", tmp_path / "HomePage"
    origin.mkdir()
    git("init", "-q", "-b", "main", cwd=origin)
    (origin / "a.txt").write_text("main", encoding="utf-8")
    git("add", ".", cwd=origin)
    git("commit", "-qm", "1", cwd=origin)
    git("switch", "-qc", "task/T177-image-stamp", cwd=origin)
    (origin / "a.txt").write_text("branch", encoding="utf-8")
    git("commit", "-qam", "2", cwd=origin)
    git("switch", "-q", "main", cwd=origin)
    subprocess.run(["git", "clone", "-q", str(origin), str(repo)], check=True, capture_output=True)
    return repo


def test_runner_uses_own_folder_and_keeps_result(tmp_path, monkeypatch):
    repo, jobs, calls = _repo(tmp_path), tmp_path / "jobs", []
    job = hp.start(jobs, repo, hp.find(FULL), url="u", mark="m", label="166", popen=lambda *a, **k: None)
    assert hp.state(job) == "running" and not hp.button(hp.find(FULL), job)["enabled"]
    monkeypatch.setattr(hp, "jobs_dir", lambda: tmp_path / "없음")
    monkeypatch.setattr(hp.code_run, "run_cli", lambda argv, cwd, timeout=0: calls.append((argv, cwd)) or (0, "✅ 3D 화면: 보임\n[결과] 성공"))
    done = hp.run_job(jobs, job["id"])
    assert done["state"] == "ok" and calls[0][1].endswith("HomePage-wt-T177") and "codex" in calls[0][0]
    assert (tmp_path / "HomePage-wt-T177" / "a.txt").read_text(encoding="utf-8") == "branch"
    assert (repo / "a.txt").read_text(encoding="utf-8") == "main"                                  # 원래 폴더는 그대로
    assert "결과 보기" in hp.button(hp.find(FULL), hp.latest(jobs, "u", "m"))["text"] and hp.latest(jobs, "u", "다른 답")["id"] == job["id"]
    assert hp.main(["done", job["id"]]) == 1                                                          # 다른 폴더의 번호
    hp.write(jobs, {**done, "state": "seen"})
    assert hp.latest(jobs, "u", "다른 답") is None and "이어받기" in hp.button(hp.find(FULL), hp.latest(jobs, "u", "m"))["text"]
    assert "건드리지 말고" in hp.message(done) and "✅ 3D 화면" in hp.message(done)
    (tmp_path / "HomePage-wt-T177" / "a.txt").write_text("하던 것", encoding="utf-8")
    hp.prepare(repo, done)                                                                          # 있던 폴더는 덮지 않음
    assert (tmp_path / "HomePage-wt-T177" / "a.txt").read_text(encoding="utf-8") == "하던 것"


def test_missing_branch_and_dead_runner_are_failures(tmp_path):
    repo, jobs = _repo(tmp_path), tmp_path / "jobs"
    job = hp.start(jobs, repo, {**hp.find(FULL), "branch": "task/T999-none", "task": "T999"}, url="u", mark="m", label="166", popen=lambda *a, **k: None)
    assert hp.run_job(jobs, job["id"])["state"] == "failed" and "git worktree" in hp.read(jobs, job["id"])["why"]
    assert hp.state({**job, "id": "20200101-000000"}) == "failed" and hp.state({**job, "pid": 999999}) == "failed"


def test_card_and_manager(tmp_path, monkeypatch, qapp):  # noqa: F811
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        repo = tmp_path / "HomePage"
        (repo / ".git").mkdir(parents=True)
        monkeypatch.setattr(cp, "data_dir", lambda *_a, **_k: tmp_path)
        said, started, sent, answers = [], [], [], [QDialog.DialogCode.Rejected, QDialog.DialogCode.Accepted]
        monkeypatch.setattr(mgr.popup, "show_text", lambda text, *_a: said.append(text))
        monkeypatch.setattr(mgr, "group_repo", lambda _k: repo)
        monkeypatch.setattr(mgr, "reply_from_dashboard", lambda *a: sent.append(a))
        monkeypatch.setattr(cp.code_run, "make_preview_dialog", lambda *_a: _Dialog(answers.pop(0)))
        monkeypatch.setattr(cp.code_run, "make_result_dialog", lambda *_a, **_k: _Dialog(QDialog.DialogCode.Accepted))
        real = hp.start
        monkeypatch.setattr(cp.handoff_pc, "start", lambda *a, **k: started.append(1) or real(*a, **k, popen=lambda *x, **y: None))
        mgr.windows[77] = {"key": "Profile 1", "folder": "Profile 1"}
        item = {"name": "166", "url": "u", "hwnd": 77, "reply_text": "x", "reply_full": FULL, "todo": "시작", "handoff": mgr.handoff_button("u", FULL)}
        card = mgr.answer_card = AnswerCard(on_handoff=mgr.handoff_from_card)
        card.show_item(item)
        assert "이어받기 (T177)" in card.handoff_btn.text() and card.trial_btn.isHidden()
        card.handoff_btn.click()
        assert not started and card.handoff_btn.isEnabled()                       # 취소
        card.handoff_btn.click()
        assert started and card.isVisible() and not card.handoff_btn.isEnabled()
        job = hp.latest(tmp_path / "handoffs", "u", cp.reply_mark(FULL))
        hp.write(tmp_path / "handoffs", {**job, "state": "ok", "output": "✅ 됨\n[결과] 성공"})
        mgr.check_handoffs()
        mgr.check_handoffs()
        assert len([s for s in said if "이어받기 끝" in s]) == 1 and "결과 보기" in card.handoff_btn.text()
        card.handoff_btn.click()
        assert len(sent) == 1 and "이어받아 했어" in sent[0][1]
        assert "결과 보기" in mgr.handoff_button("u", "그새 온 다른 답")["text"] and mgr.handoff_button("v", "그냥 답") is None
        card.close()
        mgr.windows.pop(77)
    finally:
        mgr.close()
