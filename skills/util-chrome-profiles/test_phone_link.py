"""VS Code 대화를 폰에 잇는 설정 단추 (ISSUE-218)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QSettings

import phone_link
import side_bar


def test_asks_only_when_not_decided(tmp_path):
    path = tmp_path / ".claude" / "settings.json"
    assert not phone_link.undecided(path)          # Claude Code 를 안 쓰는 PC
    path.parent.mkdir()
    assert phone_link.undecided(path)
    path.write_text('{"model": "opus"}', encoding="utf-8")
    assert phone_link.undecided(path)
    for value in ("true", "false"):
        path.write_text('{"remoteControlAtStartup": %s}' % value, encoding="utf-8")
        assert not phone_link.undecided(path)
        assert phone_link.is_on(path) == (value == "true")


def test_turn_on_keeps_other_settings_and_broken_file(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('\ufeff{"model": "opus", "permissions": {"allow": ["가"]}}', encoding="utf-8")
    phone_link.turn_on(path)
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "model": "opus", "permissions": {"allow": ["가"]}, "remoteControlAtStartup": True}
    path.write_text('{"model": ', encoding="utf-8")
    assert not phone_link.undecided(path)
    with pytest.raises(ValueError):
        phone_link.turn_on(path)
    assert path.read_text(encoding="utf-8") == '{"model": '


def test_side_bar_button_disappears_after_click(qapp, tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(phone_link, "settings_path", lambda: path)
    monkeypatch.setattr(side_bar, "QSettings",
                        lambda *_a: QSettings(str(tmp_path / "b.ini"), QSettings.Format.IniFormat))
    said = []
    bar = side_bar.SideBar(SimpleNamespace(
        screen=qapp.primaryScreen, dashboard_state=lambda: {"groups": [], "todo": []},
        popup=SimpleNamespace(show_text=lambda text, _sec: said.append(text)), automation_log=lambda *_a: None))
    try:
        assert not bar.phone_btn.isHidden() and "폰" in bar.phone_btn.text()
        bar.phone_btn.click()
        assert bar.phone_btn.isHidden() and phone_link.KEY in path.read_text(encoding="utf-8")
        assert "/remote-control" in said[-1]
        path.write_text("{broken", encoding="utf-8")
        bar._turn_on_phone_link()
        assert "못" in said[-1]
    finally:
        bar.close()
