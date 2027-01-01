import json
import importlib
import sys
from pathlib import Path
from unittest.mock import patch

import shared_json


def test_read_retries_two_permission_errors_and_preserves_old_data(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"old": 1}', encoding="utf-8")
    original = Path.read_text
    calls = 0

    def flaky(target, *args, **kwargs):
        nonlocal calls
        if target == path:
            calls += 1
            if calls < 3:
                raise PermissionError("brief lock")
        return original(target, *args, **kwargs)

    with patch.object(Path, "read_text", flaky), patch.object(shared_json.time, "sleep", lambda _: None):
        value, status = shared_json.read(path, {}, seconds=1)
    assert (value, status, calls) == ({"old": 1}, "ok", 3)


def test_read_that_stays_locked_does_not_change_file(tmp_path):
    path = tmp_path / "state.json"
    old = '{"old": 1}'
    path.write_text(old, encoding="utf-8")
    with patch.object(Path, "read_text", side_effect=PermissionError("locked")), patch.object(shared_json.time, "monotonic", side_effect=[0, 2]):
        value, status = shared_json.read(path, {}, seconds=1)
    assert (value, status) == ({}, "failed")
    assert path.read_text(encoding="utf-8") == old


def test_broken_json_is_quarantined_before_fresh_state(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"old":', encoding="utf-8")
    with patch.object(shared_json.time, "sleep", lambda _: None), patch.object(shared_json.time, "monotonic", side_effect=[0, 2]):
        value, status = shared_json.read(path, {}, seconds=1)
    assert (value, status) == ({}, "broken")
    assert not path.exists()
    assert list(tmp_path.glob("state.json.broken-*"))


def test_missing_json_is_empty_without_quarantine(tmp_path):
    path = tmp_path / "missing.json"
    assert shared_json.read(path, {}, seconds=0) == ({}, "missing")
    assert not list(tmp_path.iterdir())


def test_write_uses_distinct_temporary_file_and_replaces_atomically(tmp_path):
    path = tmp_path / "state.json"
    shared_json.write(path, json.dumps({"new": 2}))
    assert json.loads(path.read_text(encoding="utf-8")) == {"new": 2}
    assert list(tmp_path.iterdir()) == [path]


def test_usage_pause_imports_without_msvcrt(monkeypatch):
    import usage_pause
    monkeypatch.setitem(sys.modules, "msvcrt", None)
    try:
        importlib.reload(shared_json)
        assert importlib.reload(usage_pause)
    finally:
        monkeypatch.delitem(sys.modules, "msvcrt", raising=False)
        importlib.reload(shared_json)
        importlib.reload(usage_pause)
