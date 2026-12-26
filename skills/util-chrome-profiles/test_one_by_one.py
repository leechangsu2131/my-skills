"""'하나씩 이어서' 모드 (ISSUE-120): 가짜 창 목록으로 순서·닫기·건너뛰기를 시험한다."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QMenu  # noqa: E402

import chrome_profiles as cp  # noqa: E402
from test_chrome_profiles_ui import _make_manager  # noqa: E402


def test_one_by_one_idle_windows_filters_active_excluded_and_recent(qapp, tmp_path, monkeypatch):
    """시작할 때 닫을 창: 답하는 중·🚫 제외·30초 안 만진 창·기타(@) 창은 남기고 안 쓰는 창만 고른다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.set_claude_excluded(["Profile 2"], True)
        chat = "https://claude.ai/chat/13000000-0000-0000-0000-000000000001"
        mgr.cfg["claude_sids"] = [mgr.sid(k) for k in ("Profile 1", "Profile 2", "Profile 3", "Profile 6")]
        mgr.windows = {
            101: {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat},   # 답하는 중 → 유지
            102: {"key": "Profile 2", "folder": "Profile 2", "chat_url": chat},   # 🚫 제외 → 유지
            103: {"key": "Profile 3", "folder": "Profile 3", "chat_url": chat},   # 안 쓰는 Claude 창 → 닫기 대상
            104: {"key": "@CodeApp", "folder": ""},             # 기타 앱 → 유지
            105: {"key": "Profile 5", "folder": "Profile 5", "chat_url": chat},   # Claude 작업 계정 아님(선생님 개인) → 유지
            106: {"key": "Profile 6", "folder": "Profile 6", "chat_url": chat},   # ❓ 내 답 필요 → 유지
            107: {"key": "Profile 3", "folder": "Profile 3"},   # 작업 계정이지만 Claude 를 안 띄운 창 → 유지
        }
        mgr.replies = {
            101: {"status": "답하는 중"},
            103: {"status": "끝남"},
            105: {"status": "끝남"},
            106: {"status": "내 답 필요"},
        }
        monkeypatch.setattr(cp, "win_title", lambda _h: "새 탭 - Chrome")
        monkeypatch.setattr(cp, "is_foreground_window", lambda _h: False)
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 60.0)

        now = 1000.0
        assert mgr.one_by_one_idle_windows(now) == [103]

        # 30초 안에 사람이 만진 창은 닫지 않는다
        mgr._window_touched_at[103] = 980.0
        assert mgr.one_by_one_idle_windows(now) == []

        # 맨 앞 창은 늘 닫지 않는다(선생님이 보고 있을 수 있음)
        mgr._window_touched_at.clear()
        monkeypatch.setattr(cp, "is_foreground_window", lambda h: h == 103)
        assert mgr.one_by_one_idle_windows(now) == []
    finally:
        mgr.close()


def test_one_by_one_sequence_close_skip_and_menu(qapp, tmp_path, monkeypatch):
    """안 쓰는 창 닫고 → 1번 계정 단추 누름 → 답 끝남 후 창 닫고 2번 → 단추 없으면 ❓ 남기고 닫고 3번."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        past = (datetime.now() - timedelta(minutes=20)).isoformat(timespec="minutes")
        chat1 = "https://claude.ai/chat/12000000-0000-0000-0000-000000000001"
        chat2 = "https://claude.ai/chat/12000000-0000-0000-0000-000000000002"
        chat3 = "https://claude.ai/chat/12000000-0000-0000-0000-000000000003"
        mgr.cfg["closed_states"] = {
            mgr.sid("Profile 1"): {"state": "interrupted", "url": chat1, "title": "작업1", "at": past, "resume": past},
            mgr.sid("Profile 2"): {"state": "interrupted", "url": chat2, "title": "작업2", "at": past, "resume": past},
            mgr.sid("Profile 3"): {"state": "asking", "url": chat3, "title": "작업3", "at": past, "resume": past},
        }
        # 시작 전: Profile 3 의 안 쓰는 창(900)과 작업 제외 아닌 다른 안 쓰는 창(909)이 열려 있음
        mgr.windows = {900: {"key": "Profile 3", "folder": "Profile 3", "chat_url": chat3}}
        mgr.cfg["claude_sids"] = [mgr.sid(k) for k in ("Profile 1", "Profile 2", "Profile 3")]
        mgr.replies = {900: {"status": "끝남", "chat": {"messages": [{"who": "Claude", "text": "끝"}]}}}

        # 메뉴 확인: '소진된 것 모두 이어서' 옆에 '하나씩 이어서'가 있다
        menu_actions = []

        class FakeOpenMenu(QMenu):
            def exec(self_menu, *_args):
                menu_actions.extend(a.text() for a in self_menu.actions())
                return None

        monkeypatch.setattr(cp, "QMenu", FakeOpenMenu)
        mgr.open_menu()
        idx_spent = next(i for i, t in enumerate(menu_actions) if "소진된 것 모두 이어서" in t)
        assert "하나씩 이어서" in menu_actions[idx_spent + 1]

        closed, launched, notes = [], [], []
        monkeypatch.setattr(cp, "is_foreground_window", lambda _h: False)
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 60.0)
        monkeypatch.setattr(mgr, "close_now", lambda hs: (closed.extend(hs), [mgr.windows.pop(h, None) for h in hs]))
        monkeypatch.setattr(mgr, "launch_next", lambda: launched.extend(mgr.launch_queue) or mgr.launch_queue.clear())
        monkeypatch.setattr(mgr, "notify", lambda t, m: notes.append((t, m)))
        monkeypatch.setattr(cp, "page_url", lambda h: mgr.windows[h]["chat_url"])
        monkeypatch.setattr(cp, "dismiss_popups", lambda _h: [])
        monkeypatch.setattr(cp, "is_streaming", lambda h: (mgr.replies.get(h) or {}).get("status") == "답하는 중")
        monkeypatch.setattr(cp, "activate", lambda _h: True)
        monkeypatch.setattr(cp, "find_input", lambda _h: ("input", "입력칸"))
        sent = []
        monkeypatch.setattr(cp, "type_and_send", lambda h, _control, text: sent.append((h, text)) or True)
        monkeypatch.setattr(cp, "get_clipboard", lambda: "before")
        monkeypatch.setattr(cp, "set_clipboard", lambda _value: None)

        # Profile 1 은 '다시 시도' 단추 있음, Profile 2/3 은 단추 없음
        def fake_auto_click(hwnd, _names):
            if mgr.windows.get(hwnd, {}).get("key") == "Profile 1":
                return "다시 시도"
            return None

        monkeypatch.setattr(cp, "auto_click_once", fake_auto_click)

        assert mgr.start_one_by_one(confirm=False) == 3
        assert closed == [900]                              # 안 쓰는 창 먼저 닫음
        assert launched == [("Profile 1", chat1, True)]     # 첫 계정(Profile 1)만 먼저 연다
        assert list(mgr.one_by_one["active"]) == ["Profile 1"]
        assert "1/3" in mgr.dashboard_state()["todo"][0]["text"]
        menu_actions.clear()
        mgr.open_menu()
        assert any("멈추기 (1/3)" in t for t in menu_actions)

        # 끊긴 대화는 단추가 없으면 continue_by_typing 설정과 관계없이 입력한다(ISSUE-156)
        mgr.cfg["continue_by_typing"] = True

        # 1번 계정 창 901 이 뜨고 읽힘(now=False 비동기 예약 직후 step 이 돌아도 닫히지 않아야 함) → 단추 누르고 대기
        mgr.windows[901] = {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat1}
        mgr.replies[901] = {"status": "보낸 뒤 대기", "seen": 100.0, "chat": {"messages": [{"who": "나", "text": "해 줘"}]}}
        mgr.check_pending_continue(901, now=False)
        mgr.step_one_by_one(now=100.5)
        assert 901 not in closed
        assert "Profile 1" in mgr.one_by_one["active"]
        qapp.processEvents()
        mgr.step_one_by_one(now=101.0)
        assert mgr.one_by_one["active"]["Profile 1"]["phase"] == "waiting"
        assert len(launched) == 1                           # 아직 2번 계정은 안 염

        # 답이 끝남 → 901 닫고 2번 계정(Profile 2) 열기
        mgr.replies[901] = {"status": "끝남", "seen": 200.0, "chat": {"messages": [{"who": "Claude", "text": "완료"}]}}
        mgr.step_one_by_one(now=201.0)
        assert 901 in closed
        assert launched[-1] == ("Profile 2", chat2, True)
        assert list(mgr.one_by_one["active"]) == ["Profile 2"]

        # 2번 계정 창 902: 단추가 없음 → 그룹 글을 보내고 답 시작 확인 뒤 3번(Profile 3) 열기
        mgr.windows[902] = {"key": "Profile 2", "folder": "Profile 2", "chat_url": chat2}
        mgr.replies[902] = {"status": "보낸 뒤 대기", "seen": 210.0, "chat": {"messages": [{"who": "나", "text": "이어서"}]}}
        mgr.check_pending_continue(902, now=True)
        mgr.step_one_by_one(now=211.0)
        assert 902 not in closed  # 보낸 뒤에는 답이 끝날 때까지 기다림
        assert sent == [(902, "다음")]
        mgr.replies[902] = {"status": "답하는 중", "seen": 212.0,
                            "chat": {"streaming": True, "messages": [{"who": "나", "text": "이어서"}]}}
        mgr.step_one_by_one(now=212.0)
        assert 902 not in closed
        mgr.replies[902] = {"status": "끝남", "seen": 213.0,
                            "chat": {"messages": [{"who": "Claude", "text": "답"}]}}
        mgr.step_one_by_one(now=213.0)
        assert 902 in closed
        assert "Profile 2" not in mgr.manual_continue
        assert launched[-1] == ("Profile 3", chat3, True)
        assert list(mgr.one_by_one["active"]) == ["Profile 3"]

        # 3번 계정 창 903: asking(send=False) 인데 단추 없음 → 창 닫고 전체 완료
        mgr.windows[903] = {"key": "Profile 3", "folder": "Profile 3", "chat_url": chat3}
        mgr.replies[903] = {"status": "내 답 필요", "seen": 220.0, "chat": {"messages": [{"who": "Claude", "text": "어떻게 할까요?"}]}}
        mgr.check_pending_continue(903, now=True)
        mgr.step_one_by_one(now=221.0)
        assert 903 not in closed   # 물음("어떻게 할까요?")이 남은 창은 열어 둔다(ISSUE-259)
        assert mgr.one_by_one is None
    finally:
        mgr.close()


def test_one_by_one_stop_and_repause_closes_and_continues(qapp, tmp_path, monkeypatch):
    """진행 중 다시 소진되면 기록 후 닫고 다음 계정으로, 멈춤 액션으로 중단 가능."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        past = (datetime.now() - timedelta(minutes=20)).isoformat(timespec="minutes")
        chat1 = "https://claude.ai/chat/12000000-0000-0000-0000-000000000011"
        chat2 = "https://claude.ai/chat/12000000-0000-0000-0000-000000000012"
        mgr.cfg["closed_states"] = {
            mgr.sid("Profile 1"): {"state": "interrupted", "url": chat1, "title": "작업1", "at": past, "resume": past},
            mgr.sid("Profile 2"): {"state": "interrupted", "url": chat2, "title": "작업2", "at": past, "resume": past},
        }
        closed, launched = [], []
        monkeypatch.setattr(mgr, "close_now", lambda hs: (closed.extend(hs), [mgr.windows.pop(h, None) for h in hs]))
        monkeypatch.setattr(mgr, "launch_next", lambda: launched.extend(mgr.launch_queue) or mgr.launch_queue.clear())
        monkeypatch.setattr(mgr, "notify", lambda *_a: None)
        monkeypatch.setattr(cp, "page_url", lambda h: mgr.windows[h]["chat_url"])
        monkeypatch.setattr(cp, "dismiss_popups", lambda _h: [])
        monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
        monkeypatch.setattr(cp, "auto_click_once", lambda _h, _n: "계속")

        assert mgr.start_one_by_one(confirm=False) == 2
        mgr.windows[911] = {"key": "Profile 1", "folder": "Profile 1", "chat_url": chat1}
        mgr.replies[911] = {"status": "보낸 뒤 대기", "seen": 100.0, "chat": {"messages": [{"who": "나", "text": "해 줘"}]}}
        mgr.check_pending_continue(911, now=True)
        mgr.step_one_by_one(now=101.0)
        assert mgr.one_by_one["active"]["Profile 1"]["phase"] == "waiting"

        # 다시 소진됨 → 기록(closed_states) 후 창 닫고 Profile 2 로 넘어감
        later = (datetime.now() + timedelta(hours=2)).isoformat(timespec="minutes")
        mgr.pauses[mgr.sid("Profile 1")] = {"resume": later, "text": "한도", "kind": "pause"}
        mgr.step_one_by_one(now=120.0)
        assert 911 in closed
        assert mgr.closed_state("Profile 1")["resume"] == later
        assert list(mgr.one_by_one["active"]) == ["Profile 2"]

        # 현황판 멈춤 단추 액션으로 중단
        mgr.dashboard = cp.dashboard.DashboardServer(port=0)
        mgr.dashboard.actions.put({"action": "stop_one_by_one", "key": "", "hwnd": 0})
        mgr.handle_dashboard_actions()
        mgr.dashboard = None
        assert mgr.one_by_one is None
    finally:
        mgr.close()


ASK = "커밋까지 마쳤습니다. 화면에서 단추를 한 번 눌러 주세요."
DONE = "커밋까지 모두 마쳤습니다."


def _run_three(tmp_path, monkeypatch, replies, *, front=True, repause=()):
    """계정 3개를 차례로 돌린다. 각 창은 이어서 중 표시가 남은 채로 답(status, 글)을 받는다."""
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        past = (datetime.now() - timedelta(minutes=20)).isoformat(timespec="minutes")
        keys = ["Profile 1", "Profile 2", "Profile 3"]
        chats = {k: f"https://claude.ai/chat/12000000-0000-0000-0000-00000000002{i}" for i, k in enumerate(keys)}
        mgr.cfg["closed_states"] = {mgr.sid(k): {"state": "interrupted", "url": chats[k], "title": "작업",
                                                 "at": past, "resume": past} for k in keys}
        closed, launched, notes, signals = [], [], [], []
        monkeypatch.setattr(mgr, "close_now", lambda hs: (closed.extend(hs), [mgr.windows.pop(h, None) for h in hs]))
        monkeypatch.setattr(mgr, "launch_next", lambda: launched.extend(mgr.launch_queue) or mgr.launch_queue.clear())
        monkeypatch.setattr(mgr, "notify", lambda t, m: notes.append(m))
        monkeypatch.setattr(cp, "confirm_signal", lambda n, text, **_k: signals.append(n))
        monkeypatch.setattr(cp, "is_foreground_window", lambda _h: False)
        if not front:
            monkeypatch.setattr(mgr, "front_target", lambda _k: False)
        assert mgr.start_one_by_one(confirm=False) == 3
        hwnds, names, now = [], [], 100.0
        for i, (status, text) in enumerate(replies):
            key = next(iter(mgr.one_by_one["active"]))
            hwnd = 920 + i
            hwnds.append(hwnd)
            names.append(mgr.short_name(mgr.sid(key)))
            mgr.windows[hwnd] = {"key": key, "folder": key, "chat_url": chats[key]}
            mgr.replies[hwnd] = {"status": status, "seen": now + 1, "chat": {"messages": [{"who": "Claude", "text": text}]}}
            mgr.pending_continue[key] = chats[key]
            mgr._continue_dispatched.add(key)
            mgr._resume_reply_watch[key] = {}
            mgr.one_by_one["active"][key].update(phase="waiting", pressed_at=now)
            if i in repause:
                later = (datetime.now() + timedelta(hours=2)).isoformat(timespec="minutes")
                mgr.pauses[mgr.sid(key)] = {"resume": later, "text": "한도", "kind": "pause"}
            mgr.step_one_by_one(now=now + 2)
            if mgr.one_by_one:
                assert mgr.one_by_one["done"] == i + 1
                assert len(mgr.one_by_one["active"]) == 1 and key not in mgr.one_by_one["active"]
            now += 10
        assert mgr.one_by_one is None
        return hwnds, names, closed, notes, signals
    finally:
        mgr.close()


@pytest.mark.parametrize("front", [True, False])
def test_one_by_one_keeps_window_with_request(qapp, tmp_path, monkeypatch, front):
    """부탁·물음이 남은 창은 이어서 중 표시·일 그룹 여부와 관계없이 열어 두고 끝까지 간다(ISSUE-259)."""
    hwnds, names, closed, notes, signals = _run_three(
        tmp_path, monkeypatch, [("끝남", ASK), ("끝남", DONE), ("내 답 필요", "어떻게 할까요?")], front=front)
    assert closed == [hwnds[1]]
    assert notes[-1] == f"3개 계정을 하나씩 확인했습니다. 답할 창 2개는 열어 두었습니다: {names[0]}, {names[2]}"
    assert signals.count(259) == 2


def test_one_by_one_closes_done_and_repaused(qapp, tmp_path, monkeypatch):
    """할 일 없이 끝난 답과 다시 소진된 창(부탁이 있어도)은 전처럼 닫는다(ISSUE-259)."""
    hwnds, _names, closed, notes, signals = _run_three(
        tmp_path, monkeypatch, [("끝남", DONE), ("끝남", ASK), ("끝남", DONE)], repause=(1,))
    assert closed == hwnds
    assert notes[-1] == "3개 계정을 하나씩 확인했습니다."
    assert 259 not in signals
