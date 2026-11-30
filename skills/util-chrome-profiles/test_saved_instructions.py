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
