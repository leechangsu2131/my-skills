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


def test_age_upper_minutes_is_generous():
    assert work_chats.age_upper_minutes("방금") == 1
    assert work_chats.age_upper_minutes("5분 전") == 6
    assert work_chats.age_upper_minutes("1시간 전") == 120
    assert work_chats.age_upper_minutes("어제") == 2880
    assert work_chats.age_upper_minutes("3일 전") == 4 * 1440
    assert work_chats.age_upper_minutes("") is None
    assert work_chats.age_upper_minutes("12월 3일") is None


def test_last_activity_uses_last_message_with_time():
    from datetime import datetime, timedelta
    now = datetime(2026, 12, 18, 10, 0).astimezone()
    msgs = [{"who": "나", "text": "a", "when": "2시간 전"}, {"who": "Claude", "text": "b", "when": ""}]
    assert work_chats.last_activity(msgs, now) == now - timedelta(minutes=180)
    assert work_chats.last_activity([{"who": "나", "text": "a"}], now) is None


def test_opening_old_chat_does_not_replace_work_chat():
    """ISSUE-131: 확인차 연 옛 대화(마지막 글 '1시간 전')는 30분 전에 활동한 작업 대화를 바꾸지 않는다."""
    from datetime import datetime, timedelta
    now = datetime(2026, 12, 18, 10, 0).astimezone()
    record = {"url": "work", "active_at": (now - timedelta(minutes=30)).isoformat()}
    old = work_chats.last_activity([{"who": "Claude", "text": "x", "when": "1시간 전"}], now)
    assert not work_chats.is_newer(record, "old", old)
    fresh = work_chats.last_activity([{"who": "Claude", "text": "x", "when": "방금"}], now)
    assert work_chats.is_newer(record, "other", fresh)
    assert work_chats.is_newer(None, "any", old)          # 모를 때는 무엇이든 처음 기록
    assert not work_chats.is_newer(record, "work", now - timedelta(minutes=29))   # 같은 대화는 2분 넘게 늦을 때만


def test_merge_rows_keeps_unwritten_memory_row():
    disk = {"a": {"url": "x", "active_at": "2026-12-18T09:00:00+09:00"}}
    memory = {"a": {"url": "y", "active_at": "2026-12-18T09:10:00+09:00"},
              "b": {"url": "z", "active_at": "2026-12-18T08:00:00+09:00"}}
    merged = work_chats.merge_rows(disk, memory)
    assert merged["a"]["url"] == "y" and merged["b"]["url"] == "z"
