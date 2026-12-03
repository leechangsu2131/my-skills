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
                           cfg={"group_checklists": {"홈페이지": ["mor-3-2-6-perf", "math-3-2-5-perf", "math-3-2-6-perf",
                                                              "라운지 = 라운지 걷기"]}},
                           windows={11: {"key": "Profile 164", "chat_url": "https://claude.ai/chat/aaa"}},
                           chat_items={"https://claude.ai/chat/aaa": {"keys": ["라운지"], "name": "164", "group": "홈페이지",
                                                                      "at": "2099-01-01 00:00", "status": "끝남"}})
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
    # 저장소에 없는 항목도 대화로 — 열린 창이면 그 창 번호가 붙고, '작업표엔 없음' 📝
    assert rows["라운지"]["flag"] == "no_task" and rows["라운지"]["chats"][0]["hwnd"] == 11
    assert any(t.startswith("📝 홈페이지: 라운지") for t in texts)


def test_board_error_and_no_board():
    fake = SimpleNamespace(task_boards={"g": {"tasks": {}, "owners": {}, "error": "TASKS.md 를 찾지 못함"}}, cfg={},
                           windows={}, chat_items={})
    assert cp.Manager.board_card_extras(fake, "g", [], []) == {"board_error": "TASKS.md 를 찾지 못함"}
    assert cp.Manager.board_card_extras(fake, "없는 그룹", [], []) == {}
    # 저장소 없이 맡김표만 있는 그룹: 대화만으로 돈다
    fake.cfg = {"group_checklists": {"g2": ["기능 A"]}}
    todo = []
    out = cp.Manager.board_card_extras(fake, "g2", [], todo)
    assert out["checklist"][0]["flag"] == "none" and todo[0]["text"].startswith("❗ g2: 기능 A")


def test_group_repo_path_relative_to_repos_root(tmp_path):
    assert cp.group_repo_path("HomePage") == cp.REPOS_ROOT / "HomePage"
    assert cp.group_repo_path(str(tmp_path)) == tmp_path
    assert tb.read_board(tmp_path)["error"].startswith("git 저장소가 아님")


def test_note_chat_items_remembers_by_url(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "CHAT_ITEMS", tmp_path / "chat_items.json")
    monkeypatch.setattr(cp, "win_title", lambda hwnd: "수행평가 math-3-2-5-perf 수학 - Claude - Chrome")
    fake = SimpleNamespace(
        windows={5: {"key": "Profile 166"}}, profiles={"Profile 166": "166 (a@b)"}, chat_items={}, _dashboard_at=9.0,
        replies={5: {"status": "끝남", "chat": {"messages": [{"who": "Claude", "text": "mor-3-2-6-perf 도 할까요?"}]}}},
        cfg={"group_checklists": {"홈페이지": ["math-3-2-5-perf = 수학 무게", "mor-3-2-6-perf"]}},
        group_of_key=lambda key: "홈페이지")
    cp.Manager.note_chat_items(fake, 5, "https://claude.ai/chat/x")
    e = fake.chat_items["https://claude.ai/chat/x"]
    assert (e["keys"], e["how"], e["name"], e["group"]) == (["math-3-2-5-perf"], "제목", "166", "홈페이지")
    assert (tmp_path / "chat_items.json").exists() and fake._dashboard_at == 0.0
    assert "mor-3-2-6-perf 도 할까요" not in (tmp_path / "chat_items.json").read_text(encoding="utf-8")   # 대화 글은 저장 안 함
    cp.Manager.note_chat_items(fake, 5, None)   # 대화 창이 아니면 아무것도 안 함
    assert len(fake.chat_items) == 1
