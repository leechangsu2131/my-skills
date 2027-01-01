"""저장된 그룹 지침으로 일괄 바꾸기: 창마다 자기 그룹 지침·프로젝트 이름(대화상자·실행은 대역)."""
from PySide6.QtWidgets import QApplication, QDialog

import chrome_profiles as cp
from test_chrome_profiles_ui import _make_manager


def test_replace_uses_saved_group_instructions(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        for i, key in enumerate(("Profile 1", "Profile 2", "Profile 3"), start=1):
            mgr.windows[200 + i] = {"folder": key, "key": key, "aumid": "", "item": None}
        groups = {"Profile 1": "투자", "Profile 2": "투자", "Profile 3": "홈페이지"}
        monkeypatch.setattr(mgr, "group_of", lambda key: groups[key])
        mgr.cfg["group_prompts"] = {"투자": {"instructions": "[claude-web-0] ← 예시\n투자 지침 본문", "project_name": "깃랩투자"},
                                    "홈페이지": {"instructions": "홈페이지 지침 본문"}}
        seen = {}

        class FakeDialog(cp.InstructionsDialog):
            def exec(self):
                seen["saved"], seen["missing"], seen["checked"] = dict(self.saved), list(self.missing_groups), self.use_saved.isChecked()
                return QDialog.DialogCode.Accepted

        monkeypatch.setattr(cp, "InstructionsDialog", FakeDialog)
        captured = {}
        monkeypatch.setattr(mgr, "run_replace_instructions",
                            lambda windows, body, keep, ob, po, project, moved: captured.update(windows=windows, body=body, project=project))
        monkeypatch.setattr(cp, "activate", lambda h: True)
        mgr.replace_instructions(targets=[201, 202, 203])
        assert seen == {"saved": {"투자": "[claude-web-0] ← 예시\n투자 지침 본문", "홈페이지": "홈페이지 지침 본문"},
                        "missing": [], "checked": True}
        assert captured["body"] == {201: "투자 지침 본문", 202: "투자 지침 본문", 203: "홈페이지 지침 본문"}   # [이름] 줄은 빠짐
        assert captured["project"] == {201: "깃랩투자", 202: "깃랩투자", 203: ""}
    finally:
        mgr.close()


def test_clean_project_title_removes_claude_tail_and_noise():
    assert cp.clean_project_title("  깃허브 작업 — Claude 프로젝트  ") == "깃허브 작업"
    assert cp.clean_project_title("깃랩 - Claude") == "깃랩"
    for noise in ("페이지를 찾을 수 없습니다", "프로젝트", "Claude", "새 탭", "   "):
        assert cp.clean_project_title(noise) == ""


def test_choose_project_prefers_exact_then_unique_containment():
    candidates = [("깃허브 관리", "a"), ("깃허브 - Claude", "b")]
    assert cp.choose_project(candidates, "깃허브") == (("깃허브", "b"), "")
    assert cp.choose_project([("깃허브 관리", "a")], "깃허브") == (("깃허브 관리", "a"), "")
    picked, why = cp.choose_project(candidates, "깃허브")
    assert picked == ("깃허브", "b") and not why


def test_choose_project_reports_ambiguous_and_empty_names_and_deduplicates_ids():
    candidates = [("깃허브 관리", "a"), ("깃허브 작업", "b")]
    picked, why = cp.choose_project(candidates, "깃허브")
    assert picked is None and "프로젝트가 여럿 맞음" in why and "깃허브 관리" in why and "깃허브 작업" in why
    picked, why = cp.choose_project(candidates, "")
    assert picked is None and "이름이 비어 있고 프로젝트가 여럿" in why
    assert cp.choose_project([("깃허브 - Claude", "a"), ("깃허브", "a")], "") == (("깃허브", "a"), "")
    assert cp.find_saved_project({"깃허브 - Claude": "a", "깃랩 투자": "b", "깃허브": "a"}, "")[0] is None


def test_group_project_is_account_and_group_scoped_and_pinning_saves(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        sid = mgr.sid("Profile 1")
        mgr.cfg["project_ids"] = {sid: {"깃허브 - Claude": "id-a", "홈페이지": "id-b"}}
        mgr.cfg["group_project"] = {sid: {"group": "깃허브", "id": "id-a", "title": "깃허브"}}
        saves = []
        monkeypatch.setattr(mgr, "save", lambda: saves.append(True))
        assert mgr.group_project_of("Profile 1", "깃허브") == ("id-a", "깃허브")
        assert mgr.group_project_of("Profile 1", "홈페이지") is None
        assert mgr.pin_group_project("Profile 1", "홈페이지", "홈페이지 - Claude", "id-b")
        assert mgr.group_project_of("Profile 1", "홈페이지") == ("id-b", "홈페이지")
        assert saves == [True]
    finally:
        mgr.close()


def test_reach_project_prefers_group_pin_and_ignores_other_group_pin(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows[201] = {"folder": "Profile 1", "key": "Profile 1", "aumid": "", "item": None}
        sid = mgr.sid("Profile 1")
        mgr.cfg["project_ids"] = {sid: {"깃허브 관리": "id-a", "깃랩 투자": "id-b"}}
        mgr.cfg["group_project"] = {sid: {"group": "깃허브", "id": "id-a", "title": "깃허브 관리"}}
        monkeypatch.setattr(mgr, "settle_restore", lambda *_: None)
        monkeypatch.setattr(mgr, "remember_claude", lambda *_: None)
        monkeypatch.setattr(mgr, "group_of", lambda *_: "깃허브")
        monkeypatch.setattr(mgr.max_box, "isChecked", lambda: False)
        monkeypatch.setattr(cp, "page_url", lambda *_: "https://claude.ai/project/current")
        monkeypatch.setattr(cp, "dismiss_popups", lambda *_: [])
        monkeypatch.setattr(cp, "_by_name", lambda *_: True)
        navigated = []
        monkeypatch.setattr(cp, "navigate", lambda _h, url, **_kw: navigated.append(url) or True)
        monkeypatch.setattr(mgr, "save", lambda: None)
        url, why = mgr.reach_project(201, "", {}, group="깃허브")
        assert not why and navigated == ["https://claude.ai/project/id-a"]
        assert url == "https://claude.ai/project/current"  # 페이지 주소 대역
        mgr.cfg["group_project"][sid]["group"] = "투자"
        navigated.clear()
        url, why = mgr.reach_project(201, "", {}, group="깃허브")
        assert not why and not navigated and url == "https://claude.ai/project/current"
    finally:
        mgr.close()


def test_saved_project_title_cleanup_removes_noise_and_renames(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        sid = mgr.sid("Profile 1")
        mgr.cfg["project_ids"] = {sid: {"깃허브 - Claude": "id-a", "프로젝트": "bad", "깃허브": "id-a"}}
        assert mgr.clean_saved_project_titles()
        assert mgr.cfg["project_ids"][sid] == {"깃허브": "id-a"}
        assert not mgr.clean_saved_project_titles()
    finally:
        mgr.close()


def test_replace_skips_project_with_another_groups_saved_instructions(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows[201] = {"folder": "Profile 1", "key": "Profile 1", "aumid": "", "item": None}
        monkeypatch.setattr(mgr, "group_of", lambda *_: "투자")
        mgr.cfg["group_prompts"] = {
            "투자": {"instructions": "[투자작업자]\n투자 본문"},
            "깃허브": {"instructions": "[깃허브작업자]\n깃허브 본문"},
        }
        class Progress:
            def close(self): pass
        monkeypatch.setattr(mgr, "progress", lambda *_: Progress())
        monkeypatch.setattr(mgr, "pump", lambda *_: True)
        monkeypatch.setattr(mgr, "label", lambda *_: "계정")
        monkeypatch.setattr(mgr, "reach_project", lambda *_args, **_kw: ("https://claude.ai/project/id-a", ""))
        monkeypatch.setattr(mgr, "project_title_for_url", lambda *_: "깃랩 투자")
        monkeypatch.setattr(cp, "open_instructions", lambda *_: object())
        monkeypatch.setattr(cp, "read_field", lambda *_: "[작업자]\n깃허브 본문")
        monkeypatch.setattr(cp, "close_instructions", lambda *_args, **_kw: True)
        monkeypatch.setattr(cp, "automation_log", lambda *_args, **_kw: None)
        shown = []
        monkeypatch.setattr(cp.QMessageBox, "information", lambda *_args: shown.append(_args[2]))
        mgr.run_replace_instructions([201], "새 지침", 0, False, False, "", {})
        assert shown and "⚠ 다른 그룹(깃허브) 지침이 들어 있는 프로젝트" in shown[0]
    finally:
        mgr.close()


def test_pin_yields_to_explicit_other_name_and_opening_falls_back(tmp_path, monkeypatch):
    """총괄이 다른 프로젝트를 지정하면 그룹 고정보다 먼저(ISSUE-110), 여는 길은 모호해도 그룹 이름으로(ISSUE-147 검토)."""
    from test_chrome_profiles_ui import _make_manager
    mgr = _make_manager(tmp_path, monkeypatch)
    sid = "acct:a@x"
    mgr.cfg["group_prompts"] = {"투자": {"project_name": "투자 작업"}}
    mgr.cfg["project_ids"] = {sid: {"깃허브": "u1", "투자 작업": "u2", "보고서 작성": "u3"}}
    mgr.cfg["group_project"] = {sid: {"group": "투자", "id": "u2", "title": "투자 작업"}}
    assert mgr.pin_for(sid, "투자", "") == ("u2", "투자 작업")
    assert mgr.pin_for(sid, "투자", "투자작업") == ("u2", "투자 작업")
    assert mgr.pin_for(sid, "투자", "보고서 작성") is None
    assert mgr.pin_for(sid, "깃허브", "") is None
    mgr.cfg["group_project"] = {}
    monkeypatch.setattr(mgr, "sid", lambda key: key)
    monkeypatch.setattr(mgr, "group_of", lambda key: "투자")
    assert mgr.default_project_of(sid) == (("투자 작업", "u2"), "")


def test_choose_project_finds_right_name_behind_chat_title():
    """ISSUE-295: 같은 프로젝트에 대화 제목이 먼저 적혀 있어도 진짜 이름으로 찾는다."""
    saved = {"my-skills 일 잡기 및 PR": "a", "깃허브": "a", "로그인 또는 계정 만들기": "a"}
    assert cp.find_saved_project(saved, "깃허브") == (("깃허브", "a"), "")
    picked, why = cp.find_saved_project({"제목": "a", "깃허브": "a", "깃 허브": "b"}, "깃허브")
    assert picked is None and "여럿" in why   # 다른 프로젝트 둘이 같은 이름이면 그대로 여쭙는다
