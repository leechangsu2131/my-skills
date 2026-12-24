"""ISSUE-187 manager lifecycle and crash-safe assignment tests."""
import os

import pytest

import chrome_profiles as cp
import keep_alive
import state_log
from test_chrome_profiles_ui import _make_manager, qapp  # noqa: F401


@pytest.fixture
def manager_env(tmp_path, monkeypatch):
    marker = tmp_path / "manager_alive.json"
    monkeypatch.setattr(keep_alive, "marker_path", lambda: marker)
    monkeypatch.setattr(state_log, "state_dir", lambda: tmp_path / "state")
    return tmp_path, marker


def _manager(tmp_path, monkeypatch):
    return _make_manager(tmp_path, monkeypatch)


def _mark_started(manager, marker):
    keep_alive.mark_started(marker, pid=os.getpid(), created=1)
    manager._keep_alive_started = True


def test_plain_manager_leaves_no_marker(qapp, tmp_path, monkeypatch, manager_env):
    _, marker = manager_env
    manager = _manager(tmp_path, monkeypatch)
    try:
        assert not marker.exists()
    finally:
        manager.close()


def test_user_close_marks_closed(qapp, tmp_path, monkeypatch, manager_env):
    _, marker = manager_env
    manager = _manager(tmp_path, monkeypatch)
    _mark_started(manager, marker)
    manager.close()
    assert keep_alive.read_marker(marker)["closed_by_user"] is True


def test_end_reason_is_logged(qapp, tmp_path, monkeypatch, manager_env):
    """ISSUE-168: 왜 꺼졌는지 기록에 남고, 켤 때 지난번이 까닭 없이 꺼진 것인지 안다."""
    _, marker = manager_env
    logged = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines=(): logged.append((title, *lines)))
    manager = _manager(tmp_path, monkeypatch)
    _mark_started(manager, marker)
    info = keep_alive.read_marker(marker)
    assert keep_alive.last_end(info, info["started"] - 60) == "지난번은 까닭 없이 꺼짐"
    assert keep_alive.last_end(info, info["started"] + 60) == "그 뒤 PC 를 다시 켬"
    manager.close()
    assert ("매니저 끔 (ISSUE-168)", "창을 닫음") in logged
    assert keep_alive.last_end(keep_alive.read_marker(marker)) == "지난번은 직접 끔"
    assert keep_alive.last_end(None) == "지난 기록 없음"


def test_auto_and_button_restart_not_marked(qapp, tmp_path, monkeypatch, manager_env):
    _, marker = manager_env
    monkeypatch.setattr(cp.subprocess, "Popen", lambda *a, **kw: object())
    monkeypatch.setattr(cp.QApplication, "quit", lambda: None)
    for manual in (False, True):
        manager = _manager(tmp_path, monkeypatch)
        _mark_started(manager, marker)
        manager.auto_restart(manual=manual)
        assert keep_alive.read_marker(marker)["closed_by_user"] is False
        manager.deleteLater()


def test_windows_shutdown_marks_closed_at_once(qapp, tmp_path, monkeypatch, manager_env):
    _, marker = manager_env
    manager = _manager(tmp_path, monkeypatch)
    _mark_started(manager, marker)
    manager.windows_shutdown_started()   # 창이 닫히기 전에 강제로 끝나도 표시는 남아 있어야
    assert keep_alive.read_marker(marker)["closed_by_user"] is True
    manager.close()
    assert keep_alive.read_marker(marker)["closed_by_user"] is True


def test_cancelled_shutdown_watches_again(qapp, tmp_path, monkeypatch, manager_env):
    _, marker = manager_env
    manager = _manager(tmp_path, monkeypatch)
    _mark_started(manager, marker)
    manager.windows_shutdown_started()
    manager._windows_shutdown_cancelled()
    assert keep_alive.read_marker(marker)["closed_by_user"] is False
    manager.close()
    assert keep_alive.read_marker(marker)["closed_by_user"] is True


def test_setting_saved_on_this_pc(qapp, tmp_path, monkeypatch, manager_env):
    setting = tmp_path / "setting.json"
    monkeypatch.setattr(keep_alive, "setting_path", lambda: setting)
    manager = _manager(tmp_path, monkeypatch)
    try:
        assert keep_alive.revive_enabled(setting) is True
        manager.set_keep_alive(False)
        assert keep_alive.revive_enabled(setting) is False
        manager.set_keep_alive(True)
        assert keep_alive.revive_enabled(setting) is True
    finally:
        manager.close()


def test_marker_error_does_not_block_close(qapp, tmp_path, monkeypatch, manager_env):
    _, marker = manager_env
    manager = _manager(tmp_path, monkeypatch)
    _mark_started(manager, marker)
    monkeypatch.setattr(keep_alive, "mark_closed_by_user", lambda *_a, **_kw: (_ for _ in ()).throw(OSError("denied")))
    assert manager.close() is True
    assert manager.isHidden()


def test_waiting_assign_survives_crash_as_todo(qapp, tmp_path, monkeypatch, manager_env):
    base, _ = manager_env
    first = _manager(base, monkeypatch)
    message = " 원문 전체 " + "가" * 900 + " "
    first._assign_queue.append({"full": message, "group": "수업 비서", "name": "계정1"})
    first._persist_assign_waiting()
    second = _manager(base, monkeypatch)
    try:
        todos = second.cfg.get("todo_items") or {}
        assert any(item.get("full") == message or item.get("text") == message for item in todos.values())
        assert not (state_log.state_dir() / "assign_waiting.json").exists()
        assert not second._assign_queue
    finally:
        first._assign_queue.clear()
        first.close()
        second.close()


def test_sent_assign_not_left_behind(qapp, tmp_path, monkeypatch, manager_env):
    base, _ = manager_env
    manager = _manager(base, monkeypatch)
    path = state_log.state_dir() / "assign_waiting.json"
    manager._assign_queue.append({"full": "보낼 글", "group": "수업 비서"})
    manager._persist_assign_waiting()
    assert path.exists()
    manager._assign_queue.clear()
    manager._persist_assign_waiting()
    assert not path.exists()
    manager.close()


def test_broken_waiting_file_kept(qapp, tmp_path, monkeypatch, manager_env):
    base, _ = manager_env
    state_dir = state_log.state_dir()
    state_dir.mkdir(parents=True, exist_ok=True)
    path = state_dir / "assign_waiting.json"
    path.write_text("{broken", encoding="utf-8")
    manager = _manager(base, monkeypatch)
    try:
        kept = list(state_dir.glob("assign_waiting.json.broken-*"))
        assert len(kept) == 1
        assert kept[0].read_text(encoding="utf-8") == "{broken"
    finally:
        manager.close()
