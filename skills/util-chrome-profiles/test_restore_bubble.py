"""Chrome 비정상 종료 뒤 '페이지를 복원하시겠습니까?' → 복구 자동 누르기, 열고 최근 대화로 이어 가기 (ISSUE-047)."""
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
import chrome_profiles as cp  # noqa: E402


def fake_mgr(**kw):
    notes = []
    m = SimpleNamespace(cfg={}, windows={}, notify=lambda *a: notes.append(a), label=lambda h: f"창{h}",
                        statusBar=lambda: SimpleNamespace(showMessage=lambda *a: None), notes=notes, **kw)
    return m


def test_clicks_restore_only_for_profile_windows_when_idle(monkeypatch):
    clicked = []
    monkeypatch.setattr(cp, "restore_bubbles", lambda: {10: 100, 20: 200, 30: 300})
    monkeypatch.setattr(cp, "click_restore", lambda b: clicked.append(b) or True)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 10)
    m = fake_mgr()
    m.windows = {10: {"folder": "Profile 18"}, 20: {"folder": None}}   # 20 = 기타 창, 30 = 목록에 없음
    cp.Manager.check_restore_bubbles(m, 1000.0)
    assert clicked == [100] and m.windows[10]["restored_at"] == 1000.0 and m.notes
    cp.Manager.check_restore_bubbles(m, 1001.0)   # 2초 안에는 다시 안 봄
    assert clicked == [100]


def test_waits_while_typing_and_gives_up_after_three(monkeypatch):
    clicked = []
    monkeypatch.setattr(cp, "restore_bubbles", lambda: {10: 100})
    monkeypatch.setattr(cp, "click_restore", lambda b: clicked.append(b) or False)
    idle = {"s": 0}
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: idle["s"])
    m = fake_mgr()
    m.windows = {10: {"folder": "Profile 18"}}
    cp.Manager.check_restore_bubbles(m, 0.0)
    assert clicked == []          # 치는 중이면 미룸
    idle["s"] = 10
    for t in range(1, 6):
        cp.Manager.check_restore_bubbles(m, t * 3.0)
    assert clicked == [100, 100, 100]   # 못 누르면 3번까지
    m.cfg["auto_restore"] = False
    m._restore_tried = {}
    cp.Manager.check_restore_bubbles(m, 100.0)
    assert len(clicked) == 3            # 끄면 안 누름


def test_start_mode_uses_restored_claude_tab_or_reopens(monkeypatch):
    entered, launched = [], []
    monkeypatch.setattr(cp, "restore_bubbles", lambda: {})
    monkeypatch.setattr(cp, "page_url", lambda h: "chrome://newtab/")
    monkeypatch.setattr(cp, "has_claude_tab", lambda h: h == 1)
    monkeypatch.setattr(cp, "switch_to_claude_tab", lambda h: True)
    monkeypatch.setattr(cp, "QTimer", SimpleNamespace(singleShot=lambda *a: None))
    m = fake_mgr(project_start_existing_hwnds=set(), launch_queue=[], profiles={},
                 sync_windows=lambda now: None, sid=lambda k: k, launch_next=lambda: launched.append(list(m.launch_queue)),
                 enter_project_chat=lambda *a, **k: entered.append(k["targets"]))
    m.windows = {1: {"key": "A", "restored_at": 1.0}, 2: {"key": "B", "restored_at": 1.0}}
    shown = []
    monkeypatch.setattr(cp, "QMessageBox", SimpleNamespace(information=lambda *a: shown.append(a)))
    cp.Manager.finish_project_start_mode(m, ["A", "B"], attempt=3, need="claude.ai", title="t")
    assert entered == []                       # 모두 준비될 때까지 기다림(원래 방식)
    assert launched and launched[0][0][0] == "B" and launched[0][0][2] is False   # B: Claude 탭 없음 → 주소를 새 탭으로 한 번
    cp.Manager.finish_project_start_mode(m, ["A", "B"], attempt=25, need="claude.ai", title="t")
    assert entered == [[1]]                    # A: 되살아난 Claude 탭으로 바꿔 들어감
    assert len(launched) == 1 and shown        # 다시 열기는 한 번만, 끝내 안 된 B 는 알림


def test_restore_clicked_once_even_if_bubble_lingers(monkeypatch):
    """복구를 누른 뒤 작은 창이 늦게 닫혀도 다시 안 누름 — 두 번 누르면 이전 탭이 한 벌 더 되살아나
    같은 대화 탭이 둘씩 쌓임(12-04 은정·1427, ISSUE-060). 누른 것은 automation.log 에 남김."""
    clicked, logs = [], []
    monkeypatch.setattr(cp, "restore_bubbles", lambda: {10: 100})
    monkeypatch.setattr(cp, "click_restore", lambda b: clicked.append(b) or True)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 10)
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    m = fake_mgr()
    m.windows = {10: {"folder": "Profile 8"}}
    for t in range(0, 30, 3):
        cp.Manager.check_restore_bubbles(m, 1000.0 + t)
    assert clicked == [100] and logs == [("페이지 복원 작은 창 → 복구", ["창10"])]
