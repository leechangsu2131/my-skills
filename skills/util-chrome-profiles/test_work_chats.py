import json
import sys
import types

import work_chats


def test_merge_files_uses_latest_and_skips_broken(tmp_path):
    (tmp_path / "work_chats.A.json").write_text(json.dumps({"sid": {"url": "old", "active_at": "2026-01-01T10:00:00+09:00"}}), encoding="utf-8")
    (tmp_path / "work_chats.B.json").write_text(json.dumps({"sid": {"url": "new", "active_at": "2026-02-01T10:00:00+09:00"}}), encoding="utf-8")
    (tmp_path / "work_chats.bad.json").write_text("{", encoding="utf-8")
    assert work_chats.merge_files(tmp_path)["sid"]["url"] == "new"


def test_write_own_uses_pc_file_and_avoids_rewrite(tmp_path, monkeypatch):
    monkeypatch.setattr(work_chats, "pc_name", lambda: "test-pc")
    rows = {"sid": {"url": "chat", "active_at": "2026-12-18T10:00:00+09:00"}}
    path = work_chats.write_own(tmp_path, rows)
    stamp = path.stat().st_mtime_ns
    work_chats.write_own(tmp_path, rows)
    assert path.name == "work_chats.test-pc.json"
    assert path.stat().st_mtime_ns == stamp


def test_group_app_id_is_set_last(monkeypatch, tmp_path):
    import taskbar_id

    calls = []

    class Store:
        def SetValue(self, key, value):
            calls.append(key)

        def Commit(self):
            calls.append("commit")

    keys = types.SimpleNamespace(
        PKEY_AppUserModel_RelaunchDisplayNameResource="name",
        PKEY_AppUserModel_RelaunchIconResource="icon",
        PKEY_AppUserModel_RelaunchCommand="command",
        PKEY_AppUserModel_ID="id",
    )
    ps = types.SimpleNamespace(SHGetPropertyStoreForWindow=lambda *_: Store(), IID_IPropertyStore=object(),
                               PROPVARIANTType=lambda value: value)
    pkg = types.ModuleType("win32com.propsys")
    pkg.propsys, pkg.pscon = ps, keys
    monkeypatch.setitem(sys.modules, "win32com.propsys", pkg)
    monkeypatch.setattr(taskbar_id, "remember_app_id", lambda _hwnd: "Chrome.UserData.Profile4")
    assert taskbar_id.mark_group(123, "그룹", 2, "chrome.exe", tmp_path / "group.ico")
    assert calls == ["name", "icon", "command", "id", "commit"]
