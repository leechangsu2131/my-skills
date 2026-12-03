"""현황판 카드·맡김표에 저장소 작업표 붙이기(ISSUE-046) — 매니저 창 없이 메서드만."""
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
import chrome_profiles as cp  # noqa: E402
import task_board as tb  # noqa: E402
from test_task_board import board  # noqa: E402


def card(name, worker="", chat_title="", hwnd=0):
    return {"name": name, "worker": worker, "chat_title": chat_title, "key": f"Profile {name}", "hwnd": hwnd}


def test_board_card_extras():
    fake = SimpleNamespace(task_boards={"홈페이지": board()},
                           cfg={"group_checklists": {"홈페이지": ["mor-3-2-6-perf", "math-3-2-5-perf", "math-3-2-6-perf"]}})
    cards = [card("164", chat_title="수행평가 HTML 제작(2) 도덕", hwnd=11), card("163", worker="claude-web-163")]
    todo = []
    out = cp.Manager.board_card_extras(fake, "홈페이지", cards, todo)
    assert cards[0]["tasks"][0].startswith("T58 ") and cards[1]["tasks"][0].startswith("T59 ")
    rows = {r["key"]: r for r in out["checklist"]}
    t53 = rows["mor-3-2-6-perf"]["tasks"][0]
    assert (t53["who"], t53["chat_title"], t53["hwnd"]) == ("164", "수행평가 HTML 제작(2) 도덕", 11)
    assert rows["math-3-2-6-perf"]["tasks"][0]["who"] == "163"
    texts = [t["text"] for t in todo]
    assert any(t.startswith("❗ 홈페이지: math-3-2-5-perf") for t in texts)
    assert any(t.startswith("⚠ 홈페이지: mor-3-2-6-perf") and "T53(164)" in t for t in texts)


def test_board_error_and_no_board():
    fake = SimpleNamespace(task_boards={"g": {"tasks": {}, "owners": {}, "error": "TASKS.md 를 찾지 못함"}}, cfg={})
    assert cp.Manager.board_card_extras(fake, "g", [], []) == {"board_error": "TASKS.md 를 찾지 못함"}
    assert cp.Manager.board_card_extras(fake, "없는 그룹", [], []) == {}


def test_group_repo_path_relative_to_repos_root(tmp_path):
    assert cp.group_repo_path("HomePage") == cp.REPOS_ROOT / "HomePage"
    assert cp.group_repo_path(str(tmp_path)) == tmp_path
    assert tb.read_board(tmp_path)["error"].startswith("git 저장소가 아님")
