"""ISSUE-272 팝업 자리와 ISSUE-273 답할 일 치우기·판정 회귀 시험."""
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import ask_line
import chrome_profiles as cp
from test_auto_resume_slots import CHAT_1, CHAT_2, _add_win, _setup_mgr
from PySide6.QtCore import QRect, QSize


def test_bottom_left_popup_position_clips_and_stacks_on_negative_monitor():
    area = QRect(-1920, 40, 1920, 1000)  # 위 작업표시줄을 제외한 왼쪽 모니터
    first = cp.bottom_left_popup_position(area, QSize(360, 160))
    assert (first.x(), first.y()) == (-1904, 864)
    second = cp.bottom_left_popup_position(area, QSize(360, 160), [QRect(first, QSize(360, 160))])
    assert (second.x(), second.y()) == (-1904, 696)  # 8px 간격으로 먼저 뜬 안내 위
    huge = cp.bottom_left_popup_position(area, QSize(9000, 9000))
    assert (huge.x(), huge.y()) == (-1904, 56)  # 화면보다 큰 글도 안쪽으로 제한
    work_area = QRect(0, 0, 1200, 780)  # 아래 작업표시줄 제외한 영역
    bottom = cp.bottom_left_popup_position(work_area, QSize(300, 100))
    assert (bottom.x(), bottom.y()) == (16, 664)


SAVED = """있습니다.
sample-divider가 저장돼 있는데, 저장소 스킬만 고쳤습니다. 저장된 스킬에도 넣는 수정안을 올리겠습니다.
플러그인/sample-divider 업데이트됨위 카드에서 sample-divider 수정안을 확인해 주세요. 절을 하나 더했습니다. 저장을 누르셔야 반영됩니다."""


@pytest.mark.parametrize("full,ask,expected", [
    (SAVED, "", ""),
    ("", SAVED, ""),  # 화면 reply['text']만 온 경우도 끝난 카드로 판정
    (SAVED.replace("업데이트됨", ""), "수정안을 확인해 주세요", "수정안을 확인해 주세요"),
    (SAVED + "\nother.py의 옛 주소도 같이 고칠까요?", "other.py의 옛 주소도 같이 고칠까요?", "other.py의 옛 주소도 같이 고칠까요?"),
])
def test_saved_card_done_requires_update_and_no_later_question(full, ask, expected):
    assert ask_line.line(full, ask) == expected


def test_multiple_questions_show_first_and_ignore_diff_button():
    full = """결정해 주세요
• 이대로 적용할까요? 동의하시면 다시 확인하고 해당 폴더만 올립니다.
• other.py의 옛 주소 한 줄도 같이 고칠까요? 저는 같이 고치는 쪽을 권합니다.
DIFF"""
    assert ask_line.line(full, "") == "이대로 적용할까요? 외 1"
    assert ask_line.line("", "이름 정해 주세요") == ask_line.short_ask("이름 정해 주세요")


def test_real_signal_definitions_include_both_issues():
    from confirm_check import SIGNALS
    assert SIGNALS[272]["ok"] == [r"확인 신호 — 안내를 왼쪽 아래에 띄움 \(ISSUE-272\)"]
    assert SIGNALS[273]["ok"] == [r"확인 신호 — 세로줄에서 바로 치움: .+ \(ISSUE-273\)"]


def test_saved_card_finished_is_done_in_dashboard_and_close_judge(qapp, tmp_path, monkeypatch):
    import time

    m = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        _add_win(m, 11, "Profile 1", SAVED, time.time() - 300,
                 url=CHAT_1, status="내 답 필요")
        monkeypatch.setattr(m, "front_target", lambda _key: True)
        state = m.dashboard_state()
        card = {c["key"]: c for g in state["groups"] for c in g["cards"]}["Profile 1"]
        assert card["kind"] == "done" and card["finished"] is True
        assert not [t for t in state["todo"] if t.get("key") == "Profile 1" and t.get("bundle") == "ask"]
        assert m.judge_windows()[0][1:] == (True, "끝남")
    finally:
        m.close()


def test_saved_card_does_not_clear_blocked_question(qapp, tmp_path, monkeypatch):
    import time

    m = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        monkeypatch.setattr(m, "worker_name", lambda _key: "Profile 1")
        m.repo_status["Profile 1"] = "막힘 — 시험용 막힘"
        _add_win(m, 11, "Profile 1", SAVED, time.time() - 300,
                 url=CHAT_1, status="내 답 필요")
        state = m.dashboard_state()
        card = {c["key"]: c for g in state["groups"] for c in g["cards"]}["Profile 1"]
        assert card["kind"] == "ask" and card["finished"] is False
        assert [t for t in state["todo"] if t.get("key") == "Profile 1" and t.get("bundle") == "ask"]
    finally:
        m.close()


@pytest.mark.parametrize("status", ["답하는 중", "보낸 뒤 대기"])
@pytest.mark.parametrize("put_away", [False, True])
def test_put_away_does_not_finish_running_or_new_user_message(qapp, tmp_path, monkeypatch, status, put_away):
    import time

    m = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        _add_win(m, 11, "Profile 1", "작업을 마쳤습니다.", time.time() - 5, url=CHAT_1, status=status)
        if put_away:
            m.cfg.setdefault("todo_did", {})[m.sid("Profile 1")] = cp.reply_mark("작업을 마쳤습니다.")
        # last Claude answer is old; a new teacher message means the task is active.
        m.replies[11]["chat"]["messages"].append({"who": "나", "text": "이것도 해줘"})
        m._dashboard_at = 0
        state = m.dashboard_state()
        card = {c["key"]: c for g in state["groups"] for c in g["cards"]}["Profile 1"]
        assert card["kind"] == "run" and card["finished"] is False
    finally:
        m.close()


@pytest.mark.parametrize("status", ["답하는 중", "보낸 뒤 대기"])
@pytest.mark.parametrize("source", ["saved_card", "checkmark"])
def test_put_away_with_running_status_is_not_done(qapp, tmp_path, monkeypatch, status, source):
    import time

    m = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        text = SAVED if source == "saved_card" else "작업을 마쳤습니다."
        _add_win(m, 11, "Profile 1", text, time.time() - 5, url=CHAT_1, status=status)
        if source == "checkmark":
            m.cfg.setdefault("todo_did", {})[m.sid("Profile 1")] = cp.reply_mark(text)
        m._dashboard_at = 0
        state = m.dashboard_state()
        card = {c["key"]: c for g in state["groups"] for c in g["cards"]}["Profile 1"]
        assert card["kind"] == "run" and card["finished"] is False
        assert m._reply_put_away("Profile 1", m.replies[11]) is False
    finally:
        m.close()


def test_put_away_then_done_then_new_ask_and_other_status(qapp, tmp_path, monkeypatch):
    import time

    m = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        _add_win(m, 11, "Profile 1", SAVED, time.time() - 5, url=CHAT_1, status="내 답 필요")
        m.cfg.setdefault("todo_did", {})[m.sid("Profile 1")] = cp.reply_mark(cp._drop_clock(SAVED))
        m._dashboard_at = 0
        card = {c["key"]: c for g in m.dashboard_state()["groups"] for c in g["cards"]}["Profile 1"]
        assert card["kind"] == "done" and card["finished"] is True
        _add_win(m, 11, "Profile 1", "새 질문인가요?", time.time() - 5, url=CHAT_1, status="내 답 필요")
        m._dashboard_at = 0
        card = {c["key"]: c for g in m.dashboard_state()["groups"] for c in g["cards"]}["Profile 1"]
        assert card["kind"] == "ask"

        monkeypatch.setattr(m, "viewing_other", lambda _hwnd: {"status": "답하는 중", "title": "옛 대화", "url": CHAT_2, "viewing": "옛 대화"})
        m._dashboard_at = 0
        card = {c["key"]: c for g in m.dashboard_state()["groups"] for c in g["cards"]}["Profile 1"]
        assert card["kind"] == "run" and card["finished"] is False
    finally:
        m.close()


def test_last_user_message_invalidates_saved_card_and_checkmark(qapp, tmp_path, monkeypatch):
    import time

    m = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        _add_win(m, 11, "Profile 1", SAVED, time.time() - 5, url=CHAT_1, status="내 답 필요")
        m.cfg.setdefault("todo_did", {})[m.sid("Profile 1")] = cp.reply_mark(cp._drop_clock(SAVED))
        m.replies[11]["chat"]["messages"].append({"who": "나", "text": "이것도 해줘"})
        assert m._reply_put_away("Profile 1", m.replies[11]) is False
        m._dashboard_at = 0
        card = {c["key"]: c for g in m.dashboard_state()["groups"] for c in g["cards"]}["Profile 1"]
        assert card["kind"] == "ask" and card["finished"] is False
    finally:
        m.close()


@pytest.mark.parametrize("status", ["일시 중지", "메시지 없음", "", "낯선 상태"])
def test_put_away_requires_an_ask_or_done_status(status):
    class M:
        cfg = {"todo_did": {"Profile 1": cp.reply_mark("답")}}

        @staticmethod
        def sid(key):
            return key

    reply = {"status": status, "chat": {"messages": [{"who": "Claude", "text": "답"}]}}
    assert cp.Manager._reply_put_away(M(), "Profile 1", reply) is False
