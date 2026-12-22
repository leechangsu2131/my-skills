"""ISSUE-182: 작업표시줄 그룹 묶기 설정이 PC마다(레지스트리)라 켠 PC 에서만 묶였음 → 공유 config.json."""
import json

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import PySide6.QtCore as qt_core

import chrome_profiles as cp
import taskbar_id
from test_chrome_profiles_ui import _make_manager


def _fake_taskbar_settings(monkeypatch, store):
    real = qt_core.QSettings

    class Fake:
        def value(self, key, default=None, type=None):
            val = store.get(key, default)
            if type is bool:
                return bool(val)
            if type is str:
                return "" if val is None else str(val)
            return val

        def setValue(self, key, val):
            store[key] = val

        def remove(self, key):
            store.pop(key, None)

    monkeypatch.setattr(qt_core, "QSettings",
                        lambda org, app: Fake() if (org, app) == ("MySkills", "ChromeProfilesTaskbarGroups") else real(org, app))
    from PySide6.QtGui import QIcon
    monkeypatch.setattr(taskbar_id, "make_icon", lambda *a, **kw: QIcon())
    monkeypatch.setattr(taskbar_id, "mark_group", lambda *a, **kw: True)
    monkeypatch.setattr(taskbar_id, "mark_other", lambda *a, **kw: True)
    monkeypatch.setattr(taskbar_id, "restore_window", lambda hwnd: True)


def test_taskbar_group_follows_shared_config(qapp, tmp_path, monkeypatch):
    """이 PC 레지스트리엔 없어도 공유 설정이 켬이면 켜짐 — 다른 PC 에서 바꾸면 따라감."""
    _fake_taskbar_settings(monkeypatch, {})
    (tmp_path / "config.json").write_text(json.dumps(
        {"id_version": 2, "taskbar_group": True, "taskbar_edge_mode": "edge"}), encoding="utf-8")
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr.taskbar_group_box.isChecked() is True
        assert mgr.taskbar_edge_combo.currentData() == "edge"
        # 다른 PC 가 끔 → 받아들이면 화면도 꺼짐
        mgr.cfg["taskbar_group"] = False
        mgr.cfg["taskbar_edge_mode"] = "same"
        mgr.apply_widget_settings()
        assert mgr.taskbar_group_box.isChecked() is False
        assert mgr.taskbar_edge_combo.currentData() == "same"
    finally:
        mgr.close()


def test_taskbar_group_migrates_old_local_on_and_saves_shared(qapp, tmp_path, monkeypatch):
    """옛 PC 설정이 '켬'이면 공유 설정으로 옮기고, 화면에서 바꾸면 config.json 에 적힘."""
    store = {"enabled": True, "edge_mode": "edge"}
    _fake_taskbar_settings(monkeypatch, store)
    (tmp_path / "config.json").write_text(json.dumps({"id_version": 2}), encoding="utf-8")
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr.taskbar_group_box.isChecked() is True
        assert mgr.cfg["taskbar_group"] is True and mgr.cfg["taskbar_edge_mode"] == "edge"
        mgr.taskbar_group_box.setChecked(False)
        saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
        assert saved["taskbar_group"] is False
        mgr.taskbar_edge_combo.setCurrentIndex(mgr.taskbar_edge_combo.findData("same"))
        saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
        assert saved["taskbar_edge_mode"] == "same"
    finally:
        mgr.close()


def test_taskbar_group_absent_everywhere_stays_off_and_unwritten(qapp, tmp_path, monkeypatch):
    """어디에도 켠 기록이 없으면 끔 — 이 PC 가 '끔'을 공유 설정에 써서 다른 PC 의 옛 '켬'을 덮지 않음."""
    _fake_taskbar_settings(monkeypatch, {})
    (tmp_path / "config.json").write_text(json.dumps({"id_version": 2}), encoding="utf-8")
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr.taskbar_group_box.isChecked() is False
        mgr.save()
        saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
        assert "taskbar_group" not in saved
    finally:
        mgr.close()
