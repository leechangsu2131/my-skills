"""ISSUE-236 다시 켜도 작업표시줄 묶음·절전 막기는 그대로."""
import sys
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import chrome_profiles as cp
import taskbar_id
from test_chrome_profiles_ui import _make_manager


@pytest.fixture
def stores(monkeypatch):
    """창 속성 저장소 흉내 — {창: {속성: 값}}, 쓴 차례."""
    kept, writes = {}, []

    class Store:
        def __init__(self, hwnd): self.row = kept.setdefault(hwnd, {})
        def GetValue(self, key): return SimpleNamespace(GetValue=lambda: self.row.get(key))
        def SetValue(self, key, value):
            self.row[key] = value
            writes.append((key, value))
        def Commit(self): writes.append("commit")

    keys = SimpleNamespace(PKEY_AppUserModel_RelaunchDisplayNameResource="name", PKEY_AppUserModel_RelaunchIconResource="icon",
                           PKEY_AppUserModel_RelaunchCommand="command", PKEY_AppUserModel_ID="id")
    pkg = type(sys)("win32com.propsys")
    pkg.propsys = SimpleNamespace(SHGetPropertyStoreForWindow=lambda h, _i: Store(h), IID_IPropertyStore=object(),
                                  PROPVARIANTType=lambda v: v)
    pkg.pscon = keys
    monkeypatch.setitem(sys.modules, "win32com.propsys", pkg)
    monkeypatch.setattr(taskbar_id, "remember_app_id", lambda _h: "Chrome.UserData.Profile1")
    return kept, writes


def test_same_group_is_not_written_again(stores, tmp_path):
    kept, writes = stores
    mark = lambda name: taskbar_id.mark_group(7, name, 2, "chrome.exe", tmp_path / "2.ico")
    assert mark("홈페이지") and kept[7]["id"] == "MySkills.Group.2"
    writes.clear()
    assert mark("홈페이지") and writes == []
    assert mark("새 이름") and writes[-2:] == [("id", "MySkills.Group.2"), "commit"]


def test_reload_button_toggles_id_and_comes_back(stores):
    kept, writes = stores
    kept.update({1: {"id": "MySkills.Group.2"}, 2: {"id": "MySkills.Group.2"}, 3: {"id": "Chrome"}})
    assert taskbar_id.reload_button(1, 2, 3)
    assert [w[1] for w in writes if w != "commit"] == ["MySkills.Group.2.R"] * 2 + ["MySkills.Group.2"] * 2
    assert kept[3]["id"] == "Chrome" and not taskbar_id.reload_button(3)


@pytest.mark.parametrize("how,restored", [("_auto_restarting", []), ("_manual_restarting", []), ("", [7])])
def test_groups_stay_only_when_restarting(qapp, tmp_path, monkeypatch, how, restored):
    mgr = _make_manager(tmp_path, monkeypatch)
    seen = []
    monkeypatch.setattr(taskbar_id, "restore_window", lambda h: seen.append(h) or True)
    mgr.windows = {7: {"key": "P", "folder": None, "aumid": ""}}
    if how:
        setattr(mgr, how, True)
    monkeypatch.setattr(mgr, "save", lambda: None)
    mgr.close()
    mgr.windows = {}
    assert seen == restored


@pytest.mark.parametrize("holding", [True, False])
def test_awake_settles_to_real_reason(monkeypatch, holding):
    calls, notes = [], []
    monkeypatch.setattr(cp, "keep_system_awake", calls.append)
    monkeypatch.setattr(cp, "confirm_signal", lambda n, text: notes.append((n, text)))
    mgr = SimpleNamespace(_awake=False, remote=SimpleNamespace(holding=holding))
    mgr._apply_awake = lambda: cp.Manager._apply_awake(mgr)
    cp.Manager.settle_awake(mgr)
    assert calls == [holding] and ("막는 중" in notes[0][1]) == holding


def test_new_manager_blocks_sleep_before_waiting_for_the_old_one():
    import inspect
    src = inspect.getsource(cp.main)
    assert src.index("keep_system_awake(True)") < src.index("wait_for_exit") < src.index("window = Manager()")
