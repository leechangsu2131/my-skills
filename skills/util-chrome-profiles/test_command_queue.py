from pathlib import Path

import command_queue as cq


def _repo(tmp_path: Path) -> Path:
    (tmp_path / ".git").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "collect.py").write_text("import sys\nprint('args', sys.argv[1:])\n# --dry-run\n",
                                                     encoding="utf-8")
    (tmp_path / ".hidden").mkdir()
    (tmp_path / ".hidden" / "x.py").write_text("print(1)", encoding="utf-8")
    return tmp_path


def test_extract_commands_from_flattened_reply():
    # claude.ai 화면 글은 줄바꿈 없이 이어 붙어 읽힘 — 한글·Copy 에서 명령이 끝남
    text = ("이렇게 실행해 주세요 bash python scripts/collect.py --sheet 2026-12 --limit=5 Copy 그다음 "
            "py tools\\fix.py 결과를 알려 주세요. 다시: python scripts/collect.py --sheet 2026-12 --limit=5")
    assert cq.extract_commands(text) == ["python scripts/collect.py --sheet 2026-12 --limit=5",
                                         "python tools\\fix.py"]
    # 셸 기호는 명령에 안 들어감
    assert cq.extract_commands("python a.py --x; rm -rf / && echo $HOME") == ["python a.py --x"]
    assert cq.extract_commands("mypython a.py") == []
    assert cq.extract_commands("") == []


def test_check_command_only_scripts_inside_group_repo(tmp_path):
    repo = _repo(tmp_path)
    argv, why = cq.check_command("python scripts/collect.py --sheet 2026-12", repo)
    assert argv[1:] == [str((repo / "scripts" / "collect.py").resolve()), "--sheet", "2026-12"] and why == ""
    assert cq.check_command("python scripts/collect.py", None)[0] is None
    assert cq.check_command("python scripts/collect.py", tmp_path / "nope")[0] is None   # git 폴더 아님
    assert "없는 파일" in cq.check_command("python scripts/none.py", repo)[1]
    assert cq.check_command("python ../outside.py", repo)[0] is None
    assert cq.check_command("python C:/Windows/x.py", repo)[0] is None
    assert cq.check_command("python .hidden/x.py", repo)[0] is None
    assert cq.check_command("python scripts/collect.py $(whoami)", repo)[0] is None
    assert cq.check_command("node scripts/collect.py", repo)[0] is None


def test_run_command_and_result_message(tmp_path):
    repo = _repo(tmp_path)
    argv, _ = cq.check_command("python scripts/collect.py --a 1", repo)
    assert cq.has_dry_run(argv) and not cq.has_dry_run(argv + ["--dry-run"])
    code, out = cq.run_command(argv, repo, timeout=60)
    assert code == 0 and "['--a', '1']" in out
    msg = cq.result_message("python scripts/collect.py --a 1", code, "x" * 5000, limit=100)
    assert "종료 코드 0" in msg and "앞부분 생략" in msg and msg.count("x") == 100
    assert "시간 초과" in cq.result_message("c", None, "")


def test_glued_commands_split_at_next_python():
    """화면 글이 줄바꿈 없이 이어 읽혀 명령 여럿이 붙어도 따로 잡는다(ISSUE-078)."""
    text = "ts python fetch_market_weights.py --selftest python fetch_market_weights.py --spy py run.py --kospi"
    assert cq.extract_commands(text) == ["python fetch_market_weights.py --selftest",
                                         "python fetch_market_weights.py --spy", "python run.py --kospi"]
    assert cq.extract_commands("python a.py --x pyfoo") == ["python a.py --x pyfoo"]   # python 으로 시작하는 낱말은 인자
