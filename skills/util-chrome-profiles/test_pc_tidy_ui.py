import json
import time
from types import SimpleNamespace

import chrome_profiles as cp
import close_dialog
import pc_tidy
from test_pc_tidy import proc as tidy_proc, run_main_fake
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QDialog

from test_chrome_profiles_ui import _make_manager


def _pump(qapp, predicate, timeout=3):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(.01)
    qapp.processEvents()
    assert predicate()


def test_real_manager_tick_ask_close_and_pick_without_close_flag(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(pc_tidy, "data_dir", lambda *_: tmp_path)
    mgr = _make_manager(tmp_path, monkeypatch)
    calls = []
    output = {"items": [{"key": "editor.exe", "kind": "ask", "name": "문서 편집기", "mb": 420,
                        "hours": 4, "why": "4시간 넘게 안 쓰심"}], "windows": ["editor.exe"],
              "closed": [], "failed": [], "error": ""}
    monkeypatch.setattr(cp.subprocess, "run", lambda command, **kwargs: calls.append((command, kwargs)) or
                        SimpleNamespace(returncode=0, stdout=json.dumps(output), stderr=""))
    mgr._tidy_started_at = 100
    mgr._tidy_at = -9999
    mgr._tidy_busy = False
    try:
        mgr.tidy_tick(281)
        _pump(qapp, lambda: not mgr._tidy_busy)
        assert len(mgr._tidy_asks) == 1
        mgr.memory_guard.short = True
        mgr.memory_guard.percent = 90
        mgr.side_bar.sync_memory_button()
        assert "프로그램 1개" in mgr.side_bar.memory_btn.text()
        seen = {}
        def choose(dialog):
            seen["dialog"] = dialog
            assert isinstance(dialog, close_dialog.CloseDialog)
            assert dialog.program_list.count() == 1
            dialog.program_prefs["editor.exe"].setCurrentIndex(1)
            dialog._done("pick")
            return QDialog.DialogCode.Accepted
        monkeypatch.setattr(QDialog, "exec", choose)
        mgr._ask_close_spare((True, {}, None, 1))
        assert seen["dialog"].picked_programs() == ["editor.exe"]
        assert pc_tidy.load_prefs()["editor.exe"] == "always"
        _pump(qapp, lambda: len(calls) == 2)
        assert "--pick" in calls[1][0] and "--close" not in calls[1][0]
        result = {"items": [], "windows": [], "closed": [{"key": "editor.exe", "name": "문서 편집기", "mb": 420}],
                  "failed": [], "error": ""}
        mgr._tidy_finished((True, SimpleNamespace(returncode=0, stdout=json.dumps(result), stderr=""), None, 1), picked=True)
        assert mgr._tidy_asks == []
        mgr.side_bar.sync_memory_button()
        assert "프로그램 0개" not in mgr.side_bar.memory_btn.text()
        assert "고르신 프로그램 닫음: 1개" in mgr.statusBar().currentMessage()
        assert mgr._tidy_usage.path.parent == tmp_path
    finally:
        mgr.close()


def test_dialog_cancel_does_not_save_or_run_program(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(pc_tidy, "data_dir", lambda *_: tmp_path)
    calls = []
    saves = []
    monkeypatch.setattr(cp.subprocess, "run", lambda *a, **k: calls.append(a))
    monkeypatch.setattr(pc_tidy, "set_pref", lambda *a: saves.append(a))
    def cancel(dialog):
        dialog.reject()
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(QDialog, "exec", cancel)
    try:
        mgr._tidy_asks = [{"key": "editor.exe", "kind": "ask", "name": "편집기", "mb": 100, "hours": 3, "why": "오래 씀"}]
        mgr._ask_close_spare((True, {}, None, 1))
        assert not calls and not saves
    finally:
        mgr.close()


def test_pc_tidy_main_json_reaches_real_dialog_and_remembers_never(qapp, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pc_tidy, "data_dir", lambda *_: tmp_path)
    generated, _alive = run_main_fake(monkeypatch, tmp_path, capsys, [tidy_proc(age=5, window=True)],
                                       ["--json"], tabs=[{"type": "page"}], window_pids={10})
    payload = json.dumps(generated)
    assert json.loads(payload)["items"], payload
    assert json.loads(payload)["items"][0]["kind"] == "ask"

    mgr = _make_manager(tmp_path, monkeypatch)
    seen = {}
    saved = []
    real_set_pref = pc_tidy.set_pref
    def remember_pref(key, value):
        saved.append((key, value))
        real_set_pref(key, value)
    monkeypatch.setattr(pc_tidy, "set_pref", remember_pref)
    def choose(dialog):
        seen["dialog"] = dialog
        assert isinstance(dialog, close_dialog.CloseDialog)
        assert dialog.program_list.count() == 1
        dialog.program_prefs[json.loads(payload)["items"][0]["key"]].setCurrentIndex(2)
        assert dialog.ok_btn.isEnabled() and dialog.ok_btn.text() == "기억하기"
        dialog.ok_btn.click()
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(QDialog, "exec", choose)
    try:
        result = SimpleNamespace(returncode=0, stdout=payload, stderr="")
        mgr._tidy_finished((True, result, None, 1))
        assert len(mgr._tidy_asks) == 1
        mgr._ask_close_spare((True, {}, None, 1))
        assert seen["dialog"].choice == "pick"
        assert saved == [(json.loads(payload)["items"][0]["key"], "never")]
    finally:
        mgr.close()


def test_close_event_ignores_usage_permission_error_and_saves_once(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr(mgr, "_write_tidy_usage", lambda _payload: (calls.append(True),
                                                                     (_ for _ in ()).throw(PermissionError("locked"))))
    try:
        mgr.close()
        assert not mgr.isVisible()
        assert calls == [True]
        mgr.close()
        assert calls == [True]
    finally:
        if mgr.isVisible():
            mgr.close()


def test_ask_only_hotkey_opens_dialog_when_no_chrome_windows(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    opened = []
    monkeypatch.setattr(mgr, "show_manager", lambda: None)
    monkeypatch.setattr(mgr, "close_spare_windows", lambda: opened.append(True))
    try:
        mgr._tidy_asks = [{"key": "editor.exe", "kind": "ask"}]
        mgr.close_paused_by_hotkey()
        assert opened == [True]
    finally:
        mgr.close()


def test_bad_json_timeout_and_failed_job_leave_real_manager_live(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    calls = []
    def run(command, **kwargs):
        calls.append((command, kwargs))
        if len(calls) == 1:
            return SimpleNamespace(returncode=0, stdout="broken", stderr="")
        if len(calls) == 2:
            raise cp.subprocess.TimeoutExpired("pc_tidy", kwargs["timeout"])
        return SimpleNamespace(returncode=1, stdout="{}", stderr="failed")
    monkeypatch.setattr(cp.subprocess, "run", run)
    mgr._tidy_started_at = 100
    mgr._tidy_at = -9999
    try:
        for tick in (281, 2081, 3881, 5682):
            mgr.tidy_tick(tick)
            _pump(qapp, lambda: not mgr._tidy_busy)
        assert len(calls) == 4
        assert all(kwargs["timeout"] == 180 for _, kwargs in calls)
        assert mgr.isVisible() is False
        assert mgr._tidy_failure_at
        mgr.tidy_tick(7482)
        _pump(qapp, lambda: not mgr._tidy_busy)
        assert len(calls) == 5
    finally:
        mgr.close()


def test_auto_tidy_setting_persists_and_disabled_command_has_no_close(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    commands = []
    monkeypatch.setattr(cp.subprocess, "run", lambda command, **kwargs: commands.append(command) or
                        SimpleNamespace(returncode=0, stdout='{"items":[],"windows":[],"closed":[],"failed":[]}', stderr=""))
    try:
        mgr.set_auto_tidy(False)
        mgr.save()
        assert mgr._tidy_command()[-1] == "--json"
        assert "--close" not in mgr._tidy_command()
        mgr.auto_tidy_box.setChecked(True)
        mgr.save()
        assert mgr._tidy_command()[-2:] == ["--close", "--json"]
        reloaded = cp.Manager()
        try:
            assert reloaded.cfg["auto_tidy"] is True
        finally:
            reloaded.close()
    finally:
        mgr.close()


def test_usage_write_failure_leaves_no_temporary_file(tmp_path, monkeypatch):
    import pytest

    mgr = SimpleNamespace(_tidy_usage=SimpleNamespace(path=tmp_path / "app_usage.json"))

    def locked(*_args):
        raise PermissionError("locked")
    monkeypatch.setattr(cp.os, "replace", locked)
    with pytest.raises(PermissionError):
        cp.Manager._write_tidy_usage(mgr, "{}")
    assert list(tmp_path.iterdir()) == []
