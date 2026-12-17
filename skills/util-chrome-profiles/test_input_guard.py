"""사람이 쓰는 중이면 창을 안 넘김 · 주소가 덧붙지 않게 (ISSUE-063)."""
import pytest

pytest.importorskip("PySide6")
import chrome_profiles as cp  # noqa: E402


@pytest.fixture
def ticks(monkeypatch):
    state = {"now": 100_000, "last": 90_000}
    monkeypatch.setattr(cp, "_now_tick", lambda: state["now"])
    monkeypatch.setattr(cp, "_last_input_tick", lambda: state["last"])
    monkeypatch.setattr(cp.win32api, "keybd_event", lambda *a: state.update(last=state["now"]))   # 우리 키도 '마지막 입력'이 됨
    monkeypatch.setattr(cp.win32api, "MapVirtualKey", lambda *a: 0)
    monkeypatch.setitem(cp._INJECT, "tick", None)
    monkeypatch.setitem(cp._INJECT, "user_tick", None)
    return state


def test_our_own_keys_do_not_count_as_user_typing(ticks):
    assert cp.user_idle_seconds() == 10.0          # 사람이 10초 전에 마지막으로 씀
    cp.press_keys([cp.win32con.VK_CONTROL], ord("L"))   # 매니저가 키를 누름 → 마지막 입력은 우리 것
    ticks["now"] += 1000
    assert cp.user_idle_seconds() == 11.0          # 우리 키는 빼고 사람 기준
    ticks["last"] = ticks["now"] - 300             # 그 뒤 사람이 침
    ticks["now"] += 1000
    assert cp.user_idle_seconds() == pytest.approx(1.3)


def test_navigate_selects_all_and_checks_address(monkeypatch):
    keys, typed = [], ["claude.ai/projectshttps://claude.ai/project/p1", "https://claude.ai/project/p1"]
    monkeypatch.setattr(cp, "activate", lambda h: True)
    monkeypatch.setattr(cp.time, "sleep", lambda s: None)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 7)
    monkeypatch.setattr(cp, "focus_in_browser_ui", lambda h: True)
    monkeypatch.setattr(cp, "set_clipboard", lambda t: None)
    monkeypatch.setattr(cp, "press_keys", lambda mods, vk: keys.append((tuple(mods), vk)))
    monkeypatch.setattr(cp, "address_text", lambda: typed.pop(0))
    monkeypatch.setattr(cp, "page_url", lambda h: "claude.ai/project/p1")
    assert cp.navigate(7, "https://claude.ai/project/p1")
    ctrl_a = ((cp.win32con.VK_CONTROL,), ord("A"))
    assert keys.count(ctrl_a) == 2 and keys[-1] == ((), cp.win32con.VK_RETURN)   # 덧붙어 있으면 다시 고르고 붙여 넣음

    keys.clear()   # 두 번 다 덧붙으면 Esc 로 지우고 그만(Enter 안 누름)
    monkeypatch.setattr(cp, "address_text", lambda: "claude.ai/projectshttps://claude.ai/project/p1")
    assert not cp.navigate(7, "https://claude.ai/project/p1")
    assert ((), cp.win32con.VK_RETURN) not in keys and keys[-1] == ((), cp.win32con.VK_ESCAPE)


def test_pump_waits_while_user_types(qapp, monkeypatch):
    idle = iter([0.5, 1.0, 5.0, 5.0])
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: next(idle))
    monkeypatch.setattr(cp.time, "sleep", lambda s: None)
    dlg = cp.QProgressDialog("창 2개 진행 중", "멈추기", 0, 2)
    assert cp.Manager.pump(dlg, 1)
    assert dlg.labelText() == "창 2개 진행 중"     # 기다린 뒤 원래 글로
    assert cp.Manager.pump(dlg)                   # 값 없이(창 안 기다림)는 안 기다림


def test_confirm_sent_presses_send_button_when_enter_did_not_send(monkeypatch):
    """긴 글은 Enter 가 안 먹혀 글만 남을 수 있음 — 보내기 단추가 남으면 한 번 누르고, 그래도 남으면 실패(ISSUE-104)."""
    monkeypatch.setattr(cp.time, "sleep", lambda s: None)
    pressed = []

    class Button:
        def GetInvokePattern(self):
            return self

        def Invoke(self):
            pressed.append(1)

    seq = iter([None])
    monkeypatch.setattr(cp, "unsent_send_button", lambda h: next(seq))
    assert cp.confirm_sent(1) is True and not pressed                 # Enter 로 보내짐

    seq = iter([Button(), None])
    monkeypatch.setattr(cp, "unsent_send_button", lambda h: next(seq))
    assert cp.confirm_sent(1) is True and pressed == [1]              # 단추를 눌러 보내짐

    seq = iter([Button(), Button()])
    monkeypatch.setattr(cp, "unsent_send_button", lambda h: next(seq))
    assert cp.confirm_sent(1) is False                                 # 그래도 남음 → 못 보냄
