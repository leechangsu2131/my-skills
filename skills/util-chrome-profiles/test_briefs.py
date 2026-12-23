"""briefs.py · brief_run.py 단위 시험 (ISSUE-186, 조각 4).

실제 git·codex·agy 는 부르지 않고 tmp_path 와 대역만 쓴다.
"""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

import brief_run
import briefs


def _make_brief(
    path: Path,
    header: str = "<!-- 맡김: 대기 -->",
    title: str = "테스트 작업",
    branch: str = "task/186-sample",
    extra: str = "",
    newline: str = "\n",
) -> Path:
    body = (
        f"{header}{newline}"
        f"> 가지 `{branch}`{newline}"
        f"{newline}"
        f"# {title}{newline}"
        f"{extra}"
    )
    path.write_bytes(body.encode("utf-8"))
    return path


def _ok(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")


def test_scan_states_and_after(tmp_path: Path):
    _make_brief(
        tmp_path / "a.md",
        header="<!-- 맡김: 대기 -->",
        title="대기 일",
        branch="task/186-a",
        extra="ISSUE-185 가 main 에 들어간 뒤에 시작한다.\n",
    )
    _make_brief(
        tmp_path / "b.md",
        header="<!-- 맡김: 하는 중 12-23 10:00 my-skills-wt-186-b -->",
        title="하는 중 일",
        branch="task/186-b",
        extra="ISSUE-184 이 main 에 들어간 뒤\n",
    )
    _make_brief(
        tmp_path / "c.md",
        header="<!-- 맡김: 검토 기다림 12-23 10:30 my-skills-wt-186-c 30분 -->",
        title="검토 일",
        branch="task/186-c",
    )
    _make_brief(
        tmp_path / "d.md",
        header="<!-- 맡김: 멈춤 네트워크 오류 -->",
        title="멈춤 일",
        branch="task/186-d",
    )
    # 제외 대상: 표시 없음, 다른 상태, 깨진 UTF-8
    (tmp_path / "e_no_header.md").write_text("# 그냥 문서\n", encoding="utf-8")
    (tmp_path / "f_done.md").write_text(
        "<!-- 맡김: 끝남 — 합침(12-23) -->\n# 끝난 일\n", encoding="utf-8"
    )
    (tmp_path / "g_broken.md").write_bytes(b"\xff\xfe\x00\x80broken")
    # 1만 자 뒤에 적힌 가지는 읽지 않는다
    long_body = (
        "<!-- 맡김: 대기 -->\n"
        "# 긴 지시서\n"
        + ("가" * 10_050)
        + "\n> 가지 `task/should-not-read`\n"
    )
    (tmp_path / "h_long.md").write_text(long_body, encoding="utf-8")

    items = briefs.scan(tmp_path)
    by_name = {item["path"].name: item for item in items}

    assert set(by_name) == {"a.md", "b.md", "c.md", "d.md", "h_long.md"}
    assert by_name["a.md"]["state"] == "대기"
    assert by_name["a.md"]["title"] == "대기 일"
    assert by_name["a.md"]["branch"] == "task/186-a"
    assert by_name["a.md"]["after"] == 185
    assert by_name["a.md"]["note"] == ""

    assert by_name["b.md"]["state"] == "하는 중"
    assert by_name["b.md"]["note"] == "12-23 10:00 my-skills-wt-186-b"
    assert by_name["b.md"]["after"] == 184

    assert by_name["c.md"]["state"] == "검토 기다림"
    assert by_name["c.md"]["after"] == 0

    assert by_name["d.md"]["state"] == "멈춤"
    assert by_name["d.md"]["note"] == "네트워크 오류"

    assert by_name["h_long.md"]["branch"] == ""


def test_set_state_keeps_rest(tmp_path: Path):
    p = tmp_path / "crlf.md"
    rest = "> 가지 `task/186-crlf`\r\n\r\n# 제목\r\n본문 한 줄\r\n끝 줄 공백  "
    original = f"<!-- 맡김: 대기 -->\r\n{rest}".encode("utf-8")
    p.write_bytes(original)

    briefs.set_state(p, "하는 중", "12-23 10:05 my-skills-wt-186-crlf")

    updated = p.read_bytes()
    assert updated == f"<!-- 맡김: 하는 중 12-23 10:05 my-skills-wt-186-crlf -->\r\n{rest}".encode("utf-8")
    # 임시 파일이 남아 있지 않다
    assert [f.name for f in tmp_path.iterdir()] == ["crlf.md"]

    # LF 파일도 끝 바이트까지 그대로
    p2 = tmp_path / "lf.md"
    rest2 = "\n# 제목\n둘째 줄\n"
    p2.write_bytes(f"<!-- 맡김: 대기 -->{rest2}".encode("utf-8"))
    briefs.set_state(p2, "멈춤", "실패\n둘째 줄 --> 끝")
    assert p2.read_bytes() == f"<!-- 맡김: 멈춤 실패 둘째 줄 -> 끝 -->{rest2}".encode("utf-8")


@pytest.mark.parametrize(
    "bad_branch",
    [
        "",
        "main",
        "task/",
        "task/a/b",
        "task/has space",
        "task/bad;cmd",
        "task/..",
        "task/a..b",
        "task/newline\n",
        "../escape",
        "feature/186-x",
    ],
)
def test_bad_branch_rejected(tmp_path: Path, bad_branch: str):
    with pytest.raises(ValueError):
        briefs.tree_path(tmp_path / "my-skills", bad_branch)

    # 유효한 가지는 <저장소 옆>/my-skills-wt-<가지 끝 이름>
    good = briefs.tree_path(tmp_path / "my-skills", "task/186-line-up")
    assert good == (tmp_path / "my-skills-wt-186-line-up").resolve()


def test_existing_tree_not_touched(tmp_path: Path):
    repo = tmp_path / "my-skills"
    repo.mkdir()
    tree = tmp_path / "my-skills-wt-186-exist"
    tree.mkdir()
    sentinel = tree / "keep.txt"
    sentinel.write_text("건드리지 마", encoding="utf-8")

    brief = _make_brief(tmp_path / "brief.md", branch="task/186-exist")
    before = brief.read_bytes()
    calls: list[list[str]] = []

    rc = brief_run.run_brief(
        brief,
        repo,
        resume=False,
        run_cmd=lambda cmd: (calls.append(cmd), _ok(cmd))[1],
        lock_file=tmp_path / "state" / "brief_run.lock",
        codex_auth=tmp_path / "no-auth.json",
    )

    assert rc != 0
    assert calls == []
    assert sentinel.read_text(encoding="utf-8") == "건드리지 마"
    assert brief.read_bytes() == before


def test_only_one_at_a_time(tmp_path: Path, monkeypatch):
    repo = tmp_path / "my-skills"
    repo.mkdir()
    brief = _make_brief(tmp_path / "brief.md", branch="task/186-lock")
    lock = tmp_path / "state" / "brief_run.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text("424242", encoding="utf-8")

    monkeypatch.setattr(brief_run, "is_pid_alive", lambda pid: pid == 424242)
    calls: list[list[str]] = []
    before = brief.read_bytes()

    rc = brief_run.run_brief(
        brief,
        repo,
        run_cmd=lambda cmd: (calls.append(cmd), _ok(cmd))[1],
        lock_file=lock,
        codex_auth=tmp_path / "no-auth.json",
    )

    assert rc != 0
    assert calls == []
    assert lock.read_text(encoding="utf-8") == "424242"
    assert brief.read_bytes() == before


def test_dead_lock_taken_over(tmp_path: Path, monkeypatch):
    repo = tmp_path / "my-skills"
    repo.mkdir()
    brief = _make_brief(tmp_path / "brief.md", branch="task/186-takeover")
    lock = tmp_path / "state" / "brief_run.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text("999999", encoding="utf-8")

    monkeypatch.setattr(brief_run, "is_pid_alive", lambda _pid: False)
    calls: list[list[str]] = []
    times = iter([datetime(2026, 12, 23, 10, 0), datetime(2026, 12, 23, 10, 27)])
    auth = tmp_path / "auth.json"
    auth.write_text("{}", encoding="utf-8")

    rc = brief_run.run_brief(
        brief,
        repo,
        run_cmd=lambda cmd: (calls.append(cmd), _ok(cmd))[1],
        lock_file=lock,
        codex_auth=auth,
        now_fn=lambda: next(times),
    )

    assert rc == 0
    assert not lock.exists()
    assert len(calls) == 3
    assert calls[0][:4] == ["git", "-C", str(repo), "fetch"]
    assert "worktree" in calls[1]
    assert "--engine" in calls[2]
    assert calls[2][calls[2].index("--engine") + 1] == "codex"
    assert calls[2][calls[2].index("--timeout") + 1] == "2400"
    item = briefs.scan(tmp_path)[0]
    assert item["state"] == "검토 기다림"
    assert item["note"] == "12-23 10:27 my-skills-wt-186-takeover 27분"


def test_failure_reason_written(tmp_path: Path):
    repo = tmp_path / "my-skills"
    repo.mkdir()
    brief = _make_brief(tmp_path / "brief.md", branch="task/186-fail")
    lock = tmp_path / "state" / "brief_run.lock"
    long_err = "첫 줄\n" + ("할당량 초과로 실패함 " * 6)

    def fake_run(cmd: list[str]) -> subprocess.CompletedProcess:
        if cmd[0] == "git":
            return _ok(cmd)
        return subprocess.CompletedProcess(cmd, 2, stdout="", stderr=long_err)

    rc = brief_run.run_brief(
        brief,
        repo,
        run_cmd=fake_run,
        lock_file=lock,
        codex_auth=tmp_path / "no-auth.json",
    )

    assert rc == 2
    assert not lock.exists()
    item = briefs.scan(tmp_path)[0]
    assert item["state"] == "멈춤"
    assert "할당량 초과로 실패함" in item["note"]
    assert len(item["note"]) <= 60


def test_engine_without_codex_login(tmp_path: Path):
    repo = tmp_path / "my-skills"
    repo.mkdir()
    brief = _make_brief(tmp_path / "brief.md", branch="task/186-agy")
    lock = tmp_path / "state" / "brief_run.lock"
    missing_auth = tmp_path / ".codex" / "auth.json"
    calls: list[list[str]] = []

    rc = brief_run.run_brief(
        brief,
        repo,
        run_cmd=lambda cmd: (calls.append(cmd), _ok(cmd))[1],
        lock_file=lock,
        codex_auth=missing_auth,
    )

    assert rc == 0
    delegate_cmd = calls[-1]
    assert delegate_cmd[delegate_cmd.index("--engine") + 1] == "agy"
    assert "--full" in delegate_cmd
    assert "--write" in delegate_cmd
    assert delegate_cmd[delegate_cmd.index("--prompt-file") + 1] == str(brief)


def test_launch_detached(tmp_path: Path, monkeypatch):
    seen: dict = {}

    def fake_popen(cmd, **kwargs):
        seen["cmd"] = cmd
        seen["kwargs"] = kwargs
        return object()

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    brief = tmp_path / "brief.md"
    repo = tmp_path / "repo"

    brief_run.launch(brief, repo, resume=True)

    assert seen["cmd"][0] == sys.executable
    assert seen["cmd"][1] == str(Path(brief_run.__file__).resolve())
    assert seen["cmd"][2:] == [str(brief), "--repo", str(repo), "--resume"]
    assert seen["kwargs"]["shell"] is False
    assert seen["kwargs"]["stdin"] is subprocess.DEVNULL
    assert seen["kwargs"]["stdout"] is subprocess.DEVNULL
    assert seen["kwargs"]["stderr"] is subprocess.DEVNULL


def test_resume_skips_git_and_pid_check(tmp_path: Path):
    repo = tmp_path / "my-skills"
    repo.mkdir()
    tree = tmp_path / "my-skills-wt-186-resume"
    tree.mkdir()
    brief = _make_brief(tmp_path / "brief.md", branch="task/186-resume")
    lock = tmp_path / "state" / "brief_run.lock"
    calls: list[list[str]] = []

    assert brief_run.is_pid_alive(os.getpid()) is True
    assert brief_run.is_pid_alive(-1) is False

    rc = brief_run.run_brief(
        brief,
        repo,
        resume=True,
        run_cmd=lambda cmd: (calls.append(cmd), _ok(cmd))[1],
        lock_file=lock,
        codex_auth=tmp_path / "no-auth.json",
    )

    assert rc == 0
    assert len(calls) == 1
    assert calls[0][0] == sys.executable
    assert not lock.exists()
    assert briefs.scan(tmp_path)[0]["state"] == "검토 기다림"


def test_git_fetch_failure_records_reason(tmp_path: Path):
    repo = tmp_path / "my-skills"
    repo.mkdir()
    brief = _make_brief(tmp_path / "brief.md", branch="task/186-gitfail")
    lock = tmp_path / "state" / "brief_run.lock"
    calls: list[list[str]] = []

    def fake_run(cmd: list[str]) -> subprocess.CompletedProcess:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="fatal: could not read from remote")

    rc = brief_run.run_brief(
        brief,
        repo,
        run_cmd=fake_run,
        lock_file=lock,
        codex_auth=tmp_path / "no-auth.json",
    )

    assert rc == 128
    assert len(calls) == 1
    assert not lock.exists()
    item = briefs.scan(tmp_path)[0]
    assert item["state"] == "멈춤"
    assert item["note"] == "fatal: could not read from remote"

