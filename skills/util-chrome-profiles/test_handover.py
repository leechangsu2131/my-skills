"""ISSUE-251 답 카드에서 다른 계정에 넘기기 — 같은 그룹에 검토 · 다른 그룹에 보내기."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

import chrome_profiles as cp
import handover
import side_bar
import trial
from test_assign_send import _cleanup, _make_manager
from test_chrome_profiles_ui import qapp  # noqa: F401

FULL = "한 일\n• NVDA 기록을 정리했습니다.\n선생님 확인: MR !85 를 합칠까요?"


@pytest.fixture
def mgr(tmp_path, monkeypatch, qapp):  # noqa: F811
    m = _make_manager(
        tmp_path, monkeypatch, windows={},
        groups={"투자": ["P1", "P2", "P3"], "깃허브": ["P4"]},
        profiles={"P1": "172 (a@example.com)", "P2": "169 (b@example.com)",
                  "P3": "173 (c@example.com)", "P4": "179 (d@example.com)"},
    )
    m.notices = []
    m.notify = lambda title, message, *a: m.notices.append(message)
    m.open_profiles = lambda *a, **kw: None
    m._refresh_side_bar_if_visible = lambda: None
    yield m
    _cleanup(m)


def _names(m, writer="P1", group="투자"):
    cand = m._handover_pick(group, writer)
    return cand["name"] if cand else None


def test_no_number_means_no_review_button(mgr):
    assert mgr.review_button("P1", "투자", "다 했습니다. 확인해 주세요.") is None
    assert mgr.review_button("P1", "투자", FULL) == {
        "text": "🔍 169 에게 검토", "enabled": True, "tip": "MR !85 검토를 169 새 대화에 맡깁니다(Ctrl+Alt+K)."}


def test_writer_is_never_picked(mgr):
    assert _names(mgr, "P1") == "169" and _names(mgr, "P2") == "172"


@pytest.mark.parametrize("why", ["paused", "warn90", "queued", "sending", "stopped_midway"])
def test_busy_or_limited_account_is_not_picked(mgr, monkeypatch, why):
    if why in ("paused", "warn90"):   # 90% 경고도 초기화 시각이 남아 있어 같이 빠진다
        monkeypatch.setattr(mgr, "pause_of", lambda key: cp.datetime.now() + cp.timedelta(hours=1) if key == "P2" else None)
    elif why == "queued":
        mgr._assign_queue.append({"who_key": "P2"})
    elif why == "sending":
        assert mgr.send_queue.add("https://claude.ai/chat/x", 1, "P2", "169", "글", 0.0)
    else:
        monkeypatch.setattr(mgr, "idle_accounts", lambda *_a: [
            {"key": "P2", "name": "169", "why": "멈춰 기다림 — 하던 일 남았는지 확인"},
            {"key": "P3", "name": "173", "why": "창 닫힘 — 열어서"}])
    assert _names(mgr) == "173"


def test_no_idle_account_dims_the_button(mgr):
    mgr._assign_queue.extend([{"who_key": "P2"}, {"who_key": "P3"}])
    look = mgr.review_button("P1", "투자", FULL)
    assert look["enabled"] is False and "노는 계정이 없습니다" in look["tip"]


def test_pressing_twice_sends_once_and_signals_only_after_sent(mgr, monkeypatch):
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text)))
    item = {"key": "P1", "group": "투자", "name": "172", "reply_full": FULL}
    first = mgr.review_from_card(item)
    second = mgr.review_from_card(item)
    assert len(mgr._assign_queue) == 1 and not first["enabled"] and not second["enabled"]
    job = mgr._assign_queue[0]
    assert job["who_key"] == "P2" and "MR !85 를 독립 검토해 줘. 쓴 사람: 172." in job["message"]
    assert signals == []   # 줄에 올린 것만으로는 남기지 않는다
    mgr._confirm_assign_line("169", 0.0, 1.0, job["confirm251"])
    assert (251, "검토 맡김: MR !85 → 169") in signals


def _card(mgr, **more):
    card = mgr._ensure_answer_card()
    item = {"name": "172", "key": "P1", "group": "투자", "url": "https://claude.ai/chat/a", "hwnd": 7,
            "reply_text": FULL, "reply_full": FULL, "did": "NVDA 기록 정리", "todo": "MR !85 합칠까요?",
            "review": mgr.review_button("P1", "투자", FULL), "group_send": True, **more}
    card.show_item(item)
    return card, item


def _enter(widget):
    QApplication.sendEvent(widget, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier))


def test_group_send_waits_for_enter(mgr):
    card, item = _card(mgr)
    assert not card.group_btn.isHidden()
    actions = card.group_menu().actions()
    assert [a.text() for a in actions] == ["깃허브 → 179"]
    actions[0].trigger()
    assert card._mode == "assign" and card.assign_who_label.text() == "179"
    text = card.assign_msg_edit.toPlainText()
    assert text == "[투자 172 에서 넘어온 일]\n한 일: NVDA 기록 정리\n하실 일: MR !85 합칠까요?"
    assert mgr._assign_queue == []
    card.assign_msg_edit.setPlainText(text + "\n덧붙임")
    _enter(card.assign_msg_edit)          # 첫 Enter 는 확정
    assert mgr._assign_queue == []
    _enter(card.assign_msg_edit)
    assert len(mgr._assign_queue) == 1 and "덧붙임" in mgr._assign_queue[0]["message"]
    assert mgr._assign_queue[0]["confirm251"] == "다른 그룹에 보냄: 투자 172 → 깃허브 179"
    mgr._assign_queue.clear()             # 보낸 뒤에도 10분 안에는 다시 안 간다
    assert mgr._send_assign_from_card(mgr.group_send_plan(item, "깃허브")) is False and mgr._assign_queue == []
    card.show_assign()                    # 보통 일 주기 모양은 그대로
    assert not card.assign_input.isHidden() and not card.assign_msg_edit.enter_sends
    card.close()


def test_student_record_reply_has_no_group_button(mgr):
    assert trial.private("나이스에서 학생 평가를 확인해 주세요.") and not trial.private(FULL)
    card, _item = _card(mgr, group_send=False)
    assert card.group_btn.isHidden()
    card.close()


def test_hotkey_is_listed_and_presses_the_card_button(mgr):
    assert cp.DEFAULT_HOTKEYS["review"] == "Ctrl+Alt+K" and cp.check_hotkeys(dict(cp.DEFAULT_HOTKEYS)) == []
    assert len(set(cp.HOTKEY_IDS.values())) == len(cp.HOTKEY_IDS)
    assert "검토" in side_bar.HOTKEY_LABELS["review"]
    card, _item = _card(mgr)
    mgr.on_hotkey(cp.HOTKEY_IDS["review"])
    assert [j["who_key"] for j in mgr._assign_queue] == ["P2"]
    card.close()


def test_pick_skips_same_worker_name_under_another_profile():
    rows = [{"key": "other-profile", "name": "172", "why": "끝남"}]
    assert handover.pick(rows, "P1", "172") is None
