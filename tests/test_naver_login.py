"""네이버 자동 로그인 횟수 묶기(skills/_shared/naver_login.py)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "_shared"))
import naver_login as n  # noqa: E402


@pytest.fixture
def clock(monkeypatch, tmp_path):
    now = [1_800_000_000.0]
    monkeypatch.setattr(n, "central_env_path", lambda: tmp_path / ".env")
    monkeypatch.setattr(n.time, "time", lambda: now[0])
    return now


def test_two_a_day_shared_by_id_and_address(clock):
    for user in ("someone", "Someone@naver.com"):   # 클로바는 아이디, 웹메일은 주소로 부른다
        assert n.blocked(user, "x") == ""
        n.start(user, "x")
        n.finish(user, "x", True)
        clock[0] += 3600
    assert "하루 2번" in n.blocked("someone", "x") and n.blocked("other", "x") == ""
    clock[0] += 22 * 3600 + 1   # 첫 번째가 24시간 지남
    assert n.blocked("someone", "x") == ""


def test_failure_rests_a_day_until_password_changes(clock, tmp_path):
    n.start("a", "old")
    assert "끝을 모름" in n.blocked("a", "old"), "누르다 꺼져도 쉼"
    n.finish("a", "old", False, n.problem("회원님의 아이디를 보호하고 있습니다."))
    assert "보호조치" in n.blocked("a", "old") and n.blocked("a", "new") == ""
    clock[0] += n.DAY + 1
    assert n.blocked("a", "old") == ""
    n.start("a", "old")
    n.finish("a", "old", False, n.problem("비밀번호를 잘못 입력했습니다"))
    clock[0] += 9 * n.DAY
    assert n.blocked("a", "old") and n.blocked("a", "new") == "", "틀린 비밀번호는 고칠 때까지"
    assert "old" not in (tmp_path / "naver_login" / "a.json").read_text(encoding="utf-8")


def test_problem_reasons_and_no_place_to_record(monkeypatch):
    assert n.problem("자동입력 방지 문자를 입력해 주세요") == "자동입력 방지 문자가 나옴"
    assert n.problem("새로운 기기에서 로그인").startswith("2단계") and n.problem("클로바노트 홈") == ""
    monkeypatch.setattr(n, "central_env_path", lambda: None)
    assert n.blocked("a", "x"), "기록을 못 남기면 안 누름"
