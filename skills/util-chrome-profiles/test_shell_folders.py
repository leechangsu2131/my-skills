"""명령 창 폴더 여러 개·PC 마다 다른 경로·신고 글 안 잃기 (ISSUE-189)."""
import json
import os
from datetime import datetime
from pathlib import Path

import pytest

import chrome_profiles as cp
import side_bar as sb
import state_log
from test_chrome_profiles_ui import _make_manager, qapp  # noqa: F401


@pytest.fixture
def pc(tmp_path, monkeypatch):
    home, repos = tmp_path / "Users" / "user", tmp_path / "repos"
    for name in ("my-skills", "HomePage"):
        (repos / name).mkdir(parents=True)
    (home / "Documents" / "vault").mkdir(parents=True)
    monkeypatch.setattr(cp, "REPOS_ROOT", repos)
    monkeypatch.setattr(cp.Path, "home", classmethod(lambda cls: home))
    monkeypatch.setenv("USERPROFILE", str(home))
    return home, repos


def test_other_pc_path_opens_here(pc):
    home, repos = pc
    assert cp.resolve_shell_folder("C:/Users/other-pc/Documents/GitHub/my-skills") == str(repos / "my-skills")
    assert cp.resolve_shell_folder(r"C:\Users\other-pc\Documents\vault") == str(home / "Documents" / "vault")
    assert cp.resolve_shell_folder("HomePage") == str(repos / "HomePage")
    assert cp.resolve_shell_folder("C:/Users/other-pc/Documents/GitHub/leechangsu") == ""
    assert cp.resolve_shell_folder("C:/Users/other-pc/none;HomePage") == str(repos / "HomePage")
    assert cp.resolve_shell_folder("") == ""


def test_saved_form_works_on_both_pcs(pc):
    home, repos = pc
    assert cp.portable_shell_folder(str(repos / "my-skills")) == "my-skills"
    saved = cp.portable_shell_folder(str(home / "Documents" / "vault"))
    assert saved == r"%USERPROFILE%\Documents\vault" and cp.resolve_shell_folder(saved) == str(home / "Documents" / "vault")
    assert cp.portable_shell_folder("C:/Users/other-pc/x;HomePage") == "C:/Users/other-pc/x;HomePage"


def test_editor_adds_removes_and_saves_many(qapp, pc, tmp_path, monkeypatch):  # noqa: F811
    _home, repos = pc
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(mgr, "unregister_hotkeys", lambda: None)
        monkeypatch.setattr(mgr, "register_hotkeys", lambda: None)
        ed = cp.ShellFolderEditor(["my-skills", "HomePage"], mgr.cfg["hotkeys"])
        for i in range(9):
            (repos / f"r{i}").mkdir()
            ed.add_row(f"r{i}")
        ed.rows[1]["key"].setText("Ctrl+Alt+F9")
        assert ed.rows[8]["key"].isEnabled() and not ed.rows[9]["key"].isEnabled()
        ed.remove_row(ed.rows[2])
        assert mgr.save_shell_folders(ed) == []
        assert mgr.cfg["shell_folders"] == ["my-skills", "HomePage"] + [f"r{i}" for i in range(1, 9)]
        assert mgr.cfg["hotkeys"]["shell_2"] == "Ctrl+Alt+F9" and mgr.cfg["hotkeys"]["shell_4"] == "Ctrl+Alt+4"
        ed.rows[0]["key"].setText("Ctrl+Alt+Q")   # 문제 신고와 겹침 → 폴더도 안 바뀜
        ed.remove_row(ed.rows[-1])
        assert mgr.save_shell_folders(ed) and len(mgr.cfg["shell_folders"]) == 10
    finally:
        mgr.close()


def test_cancelled_browse_leaves_no_empty_row(qapp, pc, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cp.QFileDialog, "getExistingDirectory", lambda *a, **k: "")
    ed = cp.ShellFolderEditor(["my-skills"], {})
    ed.add_btn.click()
    assert ed.folders() == ["my-skills"] and len(ed.rows) == 1


def test_hotkey_five_opens_fifth_folder(qapp, pc, tmp_path, monkeypatch):  # noqa: F811
    _home, repos = pc
    orig = cp.Manager.register_hotkeys
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        spawned, grabbed = [], []
        monkeypatch.setattr(cp.shutil, "which", lambda _n: "wt.exe")
        monkeypatch.setattr(cp.subprocess, "Popen", lambda args, env=None, **_k: spawned.append(args))
        monkeypatch.setattr(mgr, "foreground_key", lambda: None)
        (repos / "fifth").mkdir()
        mgr.cfg["shell_folders"] = ["my-skills", "HomePage", "my-skills", "HomePage", "C:/Users/lee21/Documents/GitHub/fifth"]
        mgr.on_hotkey(cp.HOTKEY_IDS["shell_5"])
        assert spawned == [["wt.exe", "-d", str(repos / "fifth")]]
        monkeypatch.setattr(cp._user32, "RegisterHotKey", lambda _h, hid, _m, _v: grabbed.append(hid) or 1)
        monkeypatch.setattr(mgr, "_install_app_switch_hook", lambda *_a: True)
        monkeypatch.setattr(mgr, "_uninstall_app_switch_hook", lambda: None)
        real = orig if orig.__name__ == "register_hotkeys" else None
        if real:
            real(mgr)
            assert cp.HOTKEY_IDS["shell_5"] in grabbed and cp.HOTKEY_IDS["shell_6"] not in grabbed
    finally:
        mgr.close()


def test_missing_folder_keeps_other_pc_path(qapp, pc, tmp_path, monkeypatch):  # noqa: F811
    _home, repos = pc
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(cp.QFileDialog, "getExistingDirectory", lambda *a, **k: str(repos / "HomePage"))
        monkeypatch.setattr(cp.subprocess, "Popen", lambda *a, **k: None)
        monkeypatch.setattr(mgr, "foreground_key", lambda: None)
        mgr.cfg["shell_folders"] = ["C:/Users/other-pc/Documents/GitHub/leechangsu", "a", "b", "c"]
        mgr.open_shell_folder(0)
        assert mgr.cfg["shell_folders"] == ["C:/Users/other-pc/Documents/GitHub/leechangsu", "a", "b", "c"]
        assert json.loads(cp.SHELL_FOLDERS_HERE.read_text(encoding="utf-8"))[mgr.cfg["shell_folders"][0]] == str(repos / "HomePage")
    finally:
        mgr.close()


def test_editor_local_mapping_edge_cases(qapp, pc, tmp_path, monkeypatch):  # noqa: F811
    _home, repos = pc
    (repos / "r1").mkdir()
    (repos / "r2").mkdir()
    (repos / "r3").mkdir()
    other_a = "C:/Users/other-pc/Documents/GitHub/only-other-a"
    other_b = "C:/Users/other-pc/Documents/GitHub/only-other-b"
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        monkeypatch.setattr(mgr, "unregister_hotkeys", lambda: None)
        monkeypatch.setattr(mgr, "register_hotkeys", lambda: None)
        signals = []
        monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text)))

        # 1) 빈 줄이 앞에 있어도 없던 칸을 고치면 번호가 안 어긋나고 표에만 저장
        mgr.cfg["shell_folders"] = ["", other_a, "my-skills"]
        ed = cp.ShellFolderEditor(list(mgr.cfg["shell_folders"]), {})
        ed.rows[1]["edit"].setText("HomePage")
        assert mgr.save_shell_folders(ed) == []
        assert mgr.cfg["shell_folders"] == [other_a, "my-skills"]
        assert json.loads(cp.SHELL_FOLDERS_HERE.read_text(encoding="utf-8")) == {other_a: str(repos / "HomePage")}
        assert [s for s in signals if s[0] == 283] == [(283, "이 PC 폴더 따로 저장")]

        # 2) 창을 다시 열면 이 PC 폴더가 보이고, 안 고치고 저장하면 쓰기·확인 신호 없음
        signals.clear()
        mtime_before = cp.SHELL_FOLDERS_HERE.stat().st_mtime_ns
        wrote = []
        orig_atomic = cp.write_json_atomic
        monkeypatch.setattr(cp, "write_json_atomic", lambda p, d: (wrote.append(p), orig_atomic(p, d)))
        ed = cp.ShellFolderEditor(list(mgr.cfg["shell_folders"]), mgr.cfg["hotkeys"])
        assert ed.rows[0]["edit"].text() == "HomePage"
        assert mgr.save_shell_folders(ed) == []
        assert mgr.cfg["shell_folders"] == [other_a, "my-skills"]
        assert wrote == [] and [s for s in signals if s[0] == 283] == []
        assert cp.SHELL_FOLDERS_HERE.stat().st_mtime_ns == mtime_before

        # 3) 이미 표에 있는 칸을 다시 고치면 공용은 그대로, 표만 바뀜
        ed.rows[0]["edit"].setText("r1")
        assert mgr.save_shell_folders(ed) == []
        assert mgr.cfg["shell_folders"] == [other_a, "my-skills"]
        assert json.loads(cp.SHELL_FOLDERS_HERE.read_text(encoding="utf-8")) == {other_a: str(repos / "r1")}
        assert wrote == [cp.SHELL_FOLDERS_HERE] and [s for s in signals if s[0] == 283] == [(283, "이 PC 폴더 따로 저장")]

        # 4) 한 줄을 빼면서 없던 칸 고침 → 공용의 다른 PC 주소는 그대로
        signals.clear()
        mgr.cfg["shell_folders"] = ["my-skills", other_b, "HomePage"]
        ed = cp.ShellFolderEditor(list(mgr.cfg["shell_folders"]), mgr.cfg["hotkeys"])
        ed.remove_row(ed.rows[0])
        ed.rows[0]["edit"].setText("r2")
        assert mgr.save_shell_folders(ed) == []
        assert mgr.cfg["shell_folders"] == [other_b, "HomePage"]
        assert json.loads(cp.SHELL_FOLDERS_HERE.read_text(encoding="utf-8"))[other_b] == str(repos / "r2")

        # 5) 한 줄을 더하면서 없던 칸 고침 → 공용의 다른 PC 주소는 그대로
        mgr.cfg["shell_folders"] = [other_a, "my-skills"]
        ed = cp.ShellFolderEditor(list(mgr.cfg["shell_folders"]), mgr.cfg["hotkeys"])
        ed.rows[0]["edit"].setText("r3")
        ed.add_row("HomePage")
        assert mgr.save_shell_folders(ed) == []
        assert mgr.cfg["shell_folders"] == [other_a, "my-skills", "HomePage"]
        assert json.loads(cp.SHELL_FOLDERS_HERE.read_text(encoding="utf-8"))[other_a] == str(repos / "r3")
    finally:
        mgr.close()


def test_sheet_shows_folder_names_only_for_set_ones():
    lines = sb.hotkey_sheet_lines(cp.DEFAULT_HOTKEYS, ["C:/Users/lee21/GitHub/my-skills", "", "HomePage;x"])
    assert "Ctrl+Alt+1  명령 창: my-skills" in lines and "Ctrl+Alt+3  명령 창: HomePage" in lines
    assert not any(l.startswith(("Ctrl+Alt+2", "Ctrl+Alt+4")) for l in lines)


def test_report_note_kept_when_dialog_closed(qapp, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(state_log, "state_dir", lambda: tmp_path / "state")
    mgr = _make_manager(tmp_path, monkeypatch)
    draft = tmp_path / "state" / "report_draft.txt"
    try:
        def esc(dlg):
            dlg.setTextValue("이 PC 는 경로가 다름")
            assert draft.read_text(encoding="utf-8") == "이 PC 는 경로가 다름"   # 쓰는 도중 꺼져도 남음
            dlg.reject()
        monkeypatch.setattr(cp.QInputDialog, "exec", esc)
        assert mgr._ask_report_note() == "이 PC 는 경로가 다름" and not draft.exists()
        draft.write_text("꺼지기 전에 쓴 글", encoding="utf-8")
        monkeypatch.setattr(cp.QInputDialog, "exec", lambda dlg: None)
        assert mgr._ask_report_note() == "꺼지기 전에 쓴 글"
    finally:
        mgr.close()


def test_key_stuck_down_does_not_block_sheets(monkeypatch):
    """ISSUE-214 — 이 PC 는 한/영(0x15)·0x40 이 늘 눌린 것으로 나와 번호표가 한 번도 안 떴다."""
    import side_bar as sb
    down, clock = {0x15, 0x40}, [100.0]
    user32 = type("U", (), {"GetAsyncKeyState": staticmethod(lambda vk: 0x8000 if vk in down else 0)})
    monkeypatch.setattr(sb.ctypes, "windll", type("W", (), {"user32": user32}), raising=False)
    monkeypatch.setattr(sb, "_key_state", lambda: user32.GetAsyncKeyState)
    monkeypatch.setattr(sb.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(sb, "_stuck_keys", sb.StuckKeys())

    def at(t, *keys):
        clock[0] = t
        down.clear()
        down.update({0x15, 0x40, *keys})
        return sb._win_ctrl_alt_state(), sb._win_alt_state()

    at(100.0)
    at(103.5)
    assert at(103.6, 0x11, 0x12)[0] == (True, False)          # Ctrl+Alt 만 — 번호표
    assert at(103.7, 0x11, 0x12, 0x31)[0] == (True, True)     # 1 을 누름
    assert at(104.0, 0x12)[1] == (True, False)                # Alt 만 — 안내
    at(105.0, 0x11)
    assert at(109.0, 0x11, 0x12)[1] == (True, True)           # Ctrl 은 오래 눌러도 누른 것


def test_ctrl_alt_hold_shows_numbers_and_zero_key(qapp, tmp_path, monkeypatch):  # noqa: F811
    """몇 번이 어느 폴더인지 — Ctrl+Alt 를 누르고 있거나 Ctrl+Alt+0 (ISSUE-192)."""
    (tmp_path / "HomePage").mkdir()
    monkeypatch.setattr(cp, "REPOS_ROOT", tmp_path)
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.cfg["shell_folders"] = ["HomePage", "", "leechangsu"]
        assert mgr.shell_folder_rows() == [(1, "HomePage", True), (3, "leechangsu", False)]
        sheet = mgr.side_bar.hotkey_sheet
        card = sheet.folder_sheet
        sheet.poll_folders(1.0, (True, False))
        assert not card.isVisible()
        sheet.poll_folders(1.4, (True, False))
        assert card.isVisible() and "HomePage" in card.text() and "이 PC 에 없음" in card.text()
        assert "명령 창 결과를 대화에 넣기" in card.text() and "명령 창 폴더 4" not in card.text()
        sheet.poll_folders(1.5, (True, True))    # 번호를 누르면 사라짐
        assert not card.isVisible()
        sheet.poll_folders(2.5, (True, False))   # 누른 채로는 다시 안 뜸
        assert not card.isVisible()
        sheet.poll_folders(2.6, (False, False))
        mgr.on_hotkey(cp.HOTKEY_IDS["shell_list"])
        sheet.poll_folders(2.7, (False, False))  # 0 으로 띄운 것은 손을 떼도 6초
        assert card.isVisible() and card.pinned.isActive()
    finally:
        mgr.close()
