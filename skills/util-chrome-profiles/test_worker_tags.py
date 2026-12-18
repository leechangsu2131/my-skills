"""작업자 이름표·저장소 현황 해석(화면 없이)."""
import time

import chrome_profiles as cp


def test_worker_name_in():
    assert cp.worker_name_in("[claude-web-163]  ← 이 대괄호 안이 내 작업자 이름이다") == "claude-web-163"
    assert cp.worker_name_in("[claude-web-lee2131@hanmail]") == "claude-web-lee2131@hanmail"
    assert cp.worker_name_in("# 프로젝트 지침: 볼트") is None
    assert cp.worker_name_in("[ 띄어쓰기 있음 ]") is None


def test_worker_name_from_page():
    page = "프로젝트\n깃랩 관리\n지침\n[claude-web-165] ← 이름\n메모리\n나만"
    assert cp.worker_name_from_page(page) == "claude-web-165"
    assert cp.worker_name_from_page("지침\n# 프로젝트 지침: 이창수") is None
    assert cp.worker_name_from_page("대화\n[claude-web-1] 인용") is None   # '지침' 카드 바로 아래가 아니면 안 잡음


def test_parse_worklog_and_short():
    md = ("# 작업 현황\n\n**작업자 일지 마지막 줄 (main)**\n"
          "- ag-1: 2026-11-29 22:51 그만둠 (브랜치 task/x → main)\n"
          "- claude-web-한멜: claude-web-한멜: 2026-11-29 16:23 PR 올림 — S8 guide\n"
          "- claude-web-173: 2026-11-29 21:41 T118 PR 올림 — 쉬는 시간\n"
          "- codex: 2026-11-26 16:10 막힘 — 확인 필요\n\n**다른 절**\n- x: y\n")
    got = cp.parse_worklog(md)
    assert set(got) == {"ag-1", "claude-web-한멜", "claude-web-173", "codex"}
    assert got["claude-web-한멜"].startswith("2026-11-29 16:23 PR 올림")
    assert cp.short_repo(got["codex"]) == "막힘 11-26 16:10"
    today = time.strftime("%Y-%m-%d")
    assert cp.short_repo(f"{today} 09:05 T1 PR 올림") == "PR 올림 09:05"
    assert cp.short_repo("메모만") == "일지"


def test_recommend_actions(tmp_path, monkeypatch):
    """화면 상태 + 일지로 추천: 기다림·판단·새로·이어서. 실행 쪽은 run_group_mode 를 대역으로."""
    import pytest
    from datetime import datetime
    from PySide6.QtWidgets import QApplication, QMessageBox
    from test_chrome_profiles_ui import _make_manager
    app = QApplication.instance() or QApplication([])
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        for i, key in enumerate(("Profile 1", "Profile 2", "Profile 3"), start=1):
            mgr.windows[100 + i] = {"folder": key, "key": key, "aumid": "", "item": None}
            mgr.set_worker_name(key, f"web-{i}")
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        mgr.repo_status = {"web-1": f"{now} T1 PR 올림 — 끝", "web-2": "2026-01-01 09:00 T0 PR 올림 — 옛날", "web-3": f"{now} 시작"}
        chat = lambda status: {"chat": {"messages": [], "streaming": False}, "status": status, "seen": 0}
        mgr.replies = {101: chat("끝남"), 102: chat("끝남"), 103: chat("답하는 중")}
        assert mgr.recommend_action(101)[0] == "new"        # 오늘 PR 올림 + 대기 → 새 채팅으로 다음 일
        assert mgr.recommend_action(102)[0] == "continue"   # 옛 일지 + 대기 → 이어서
        assert mgr.recommend_action(103)[0] == "wait"       # 답하는 중
        mgr.replies[103] = chat("내 답 필요")
        assert mgr.recommend_action(103)[0] == "look"
        # ISSUE-087: 90% 경고는 일시 중지가 아님 — 답에 맞는 추천 + 경고 글
        mgr.pauses[mgr.sid("Profile 3")] = {"resume": "2026-12-10T00:20", "kind": "warn", "pct": 90}
        rec, why = mgr.recommend_action(103)
        assert rec == "look" and "⚠ 사용량 90%" in why and "일시 중지" not in why
        mgr.pauses[mgr.sid("Profile 3")]["kind"] = "pause"   # 진짜 일시 중지면 그대로 기다림
        assert mgr.recommend_action(103)[0] == "wait"
        mgr.pauses.pop(mgr.sid("Profile 3"))
        mgr.replies[103] = chat("메시지 없음")
        assert mgr.recommend_action(103)[0] == "new"

        called = []
        monkeypatch.setattr(mgr, "run_group_mode", lambda mode, hwnds, quiet=False: (called.append((mode, sorted(hwnds))), (["ok"], []))[1])
        monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
        monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
        mgr.run_recommended(targets=[101, 102, 103])
        assert called == [("continue", [102]), ("new", [101, 103])]

        # only_actions=("continue",) 로 부르면 '이어서' 창(102)만 실행하고 '새로' 창(101, 103)은 건드리지 않음
        called.clear()
        mgr.run_recommended(targets=[101, 102, 103], only_actions=("continue",))
        assert called == [("continue", [102])]
    finally:
        mgr.close()


def test_is_asking_reply_and_continue_in_chat(tmp_path, monkeypatch):
    """선택지 문구/'사용자가 결정하거나 해줄 일:' 감지 + 이미 /chat/ 창이면 프로젝트 이동 없이 바로 이어서 진행."""
    import chrome_profiles as cp
    from PySide6.QtWidgets import QApplication, QMessageBox
    from test_chrome_profiles_ui import _make_manager
    assert cp.is_asking_reply("아래 중 하나를 선택해 주세요.\n1. A안\n2. B안") is True
    assert cp.is_asking_reply("진행 완료.\n사용자가 결정하거나 해줄 일: 1. 설정 확인") is True
    assert cp.is_asking_reply("진행 완료.\n사용자가 결정하거나 해줄 일: 없음") is False

    app = QApplication.instance() or QApplication([])
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows[201] = {"folder": "Profile 1", "key": "Profile 1", "aumid": "", "item": None}
        monkeypatch.setattr(cp, "page_url", lambda h: "https://claude.ai/chat/existing-chat")
        monkeypatch.setattr(cp, "dismiss_popups", lambda h: [])
        monkeypatch.setattr(cp, "is_streaming", lambda h: False)
        monkeypatch.setattr(cp, "auto_click_once", lambda h, names: None)
        monkeypatch.setattr(cp, "find_input", lambda h: ("dummy_ctrl",))
        sent = []
        monkeypatch.setattr(cp, "type_and_send", lambda h, ctrl, txt: sent.append((h, txt)) or True)
        monkeypatch.setattr(mgr, "reach_project", lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not navigate")))
        monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
        monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
        mgr.run_group_mode("continue", targets=[201], quiet=True)
        assert sent == []   # 기본은 단추만 — 단추 없으면 입력 안 함(ISSUE-125)
        mgr.cfg["continue_by_typing"] = True
        mgr.run_group_mode("continue", targets=[201], quiet=True)
        assert sent == [(201, "다음")]
    finally:
        mgr.close()
