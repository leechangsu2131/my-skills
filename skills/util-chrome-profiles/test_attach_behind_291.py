"""ISSUE-291: 파일 첨부도 손 쉼 20초를 기다리지 않게 — 잠깐 Ctrl+V 후 바로 복귀, 칩은 뒤에서 대기."""
import pytest
import chrome_profiles as cp
from test_quiet_open import _bare_manager

URL = "https://claude.ai/chat/a"
PROJECT = "https://claude.ai/project/class-id"
TEXT = "파일 확인해 주세요"


class AttachRig:
    def __init__(self, monkeypatch):
        self.front = 11
        self.seq = 100
        self.clip = [(cp.win32con.CF_UNICODETEXT, "원래 복사한 글")]
        self.actions = []
        self.chips = []
        self.iconic = False
        self.has_input = True
        self.idle = 9.0
        self.can_activate = True
        self.switch_before_paste = False
        self.user_copied_during_wait = False
        self.user_picked = False
        self.raise_on_paste = False
        self.restored_clip = None
        self.signals = []
        self.logs = []
        self.now = 0.0
        cp._typing_interrupted.clear()
        cp._typing_why.clear()
        cp._attached_at.clear()
        cp._sent_quietly.clear()

        class FakeControl:
            def SetFocus(_self):
                self.actions.append("focus")
                if self.can_activate:
                    self.front = 22

        monkeypatch.setattr(cp, "QUIET_SEND", True)
        monkeypatch.setattr(cp.time, "monotonic", lambda: self.now)
        monkeypatch.setattr(cp.time, "sleep", lambda s: setattr(self, "now", self.now + s))
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: self.idle)
        monkeypatch.setattr(cp.win32gui, "IsIconic", lambda _h: self.iconic)
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: self.front)
        monkeypatch.setattr(cp, "user_picked_window", lambda _h: self.user_picked)
        monkeypatch.setattr(cp, "find_input", lambda _h: (FakeControl(), "칸") if self.has_input else None)
        monkeypatch.setattr(cp, "_wait_focus", lambda _c, _l=0.15: self._after_focus())
        monkeypatch.setattr(cp, "activate", self._activate)
        monkeypatch.setattr(cp, "keep_foreground", self._keep)
        monkeypatch.setattr(cp, "_snapshot_clipboard", lambda: list(self.clip))
        monkeypatch.setattr(cp, "_clipboard_seq", lambda: self.seq)
        monkeypatch.setattr(cp, "set_clipboard_files", self._set_files)
        monkeypatch.setattr(cp, "_restore_clipboard", self._restore)
        monkeypatch.setattr(cp, "press_ctrl_v", self._paste)
        monkeypatch.setattr(cp, "attached_names", self._attached)
        monkeypatch.setattr(cp, "confirm_signal", lambda n, *a, **k: self.signals.append(n))
        monkeypatch.setattr(cp, "automation_log", lambda tag, lines: self.logs.append((tag, lines)))

    def _activate(self, hwnd):
        self.actions.append("activate")
        if self.can_activate:
            self.front = hwnd
            return True
        return False

    def _keep(self, home):
        self.actions.append(("restore_fg", home))
        self.front = home

    def _after_focus(self):
        if self.switch_before_paste:
            self.front = 99
        return True

    def _set_files(self, paths):
        self.actions.append(("set_files", list(paths)))
        self.seq += 1

    def _restore(self, snap, expected_seq):
        if self.seq != expected_seq:
            self.actions.append("skip_restore_clip")
            return False
        self.restored_clip = snap
        self.seq += 1
        self.actions.append("restore_clip")
        return True

    def _paste(self):
        if self.raise_on_paste:
            raise RuntimeError("boom")
        self.actions.append("ctrl_v")
        if self.user_copied_during_wait:
            self.seq += 1

    def _attached(self, _hwnd, names):
        return [n for n in names if n in self.chips]


@pytest.fixture
def rig(monkeypatch):
    return AttachRig(monkeypatch)


def test_attach_behind_success_restores_fg_and_clipboard(rig, tmp_path):
    f = tmp_path / "memo.txt"
    f.write_text("hi", encoding="utf-8")
    rig.chips = ["memo.txt"]
    assert cp.attach_behind(22, [str(f)]) == ""
    assert rig.front == 11
    assert rig.restored_clip == [(cp.win32con.CF_UNICODETEXT, "원래 복사한 글")]
    assert ("restore_fg", 11) in rig.actions
    assert "ctrl_v" in rig.actions
    # 칩 확인 전에 창 복귀가 먼저 일어남
    assert rig.actions.index(("restore_fg", 11)) < rig.actions.index("restore_clip")
    assert rig.signals == [291]
    assert (22, str(f)) in cp._attached_at


def test_attach_behind_skips_restore_if_user_copied_meanwhile(rig, tmp_path):
    f = tmp_path / "memo.txt"
    f.write_text("hi", encoding="utf-8")
    rig.chips = ["memo.txt"]
    rig.user_copied_during_wait = True
    assert cp.attach_behind(22, [str(f)]) == ""
    assert "skip_restore_clip" in rig.actions
    assert rig.restored_clip is None


def test_attach_behind_missing_file_touches_nothing(rig, tmp_path):
    missing = tmp_path / "없음.hwpx"
    why = cp.attach_behind(22, [str(missing)])
    assert why.startswith("파일이 없음")
    assert rig.actions == [] and rig.front == 11


def test_attach_behind_busy_hands_touches_nothing(rig, tmp_path):
    f = tmp_path / "memo.txt"
    f.write_text("hi", encoding="utf-8")
    rig.idle = 0.0
    assert cp.attach_behind(22, [str(f)]) == "손을 안 떼심"
    assert cp._typing_interrupted[22] is True
    assert rig.actions == [] and rig.front == 11


def test_attach_behind_chips_missing_returns_error_and_records_partial(rig, tmp_path):
    f1 = tmp_path / "a.txt"
    f2 = tmp_path / "b.txt"
    f1.write_text("1", encoding="utf-8")
    f2.write_text("2", encoding="utf-8")
    rig.chips = ["a.txt"]   # b.txt 만 안 뜸
    why = cp.attach_behind(22, [str(f1), str(f2)], timeout=1.0)
    assert why == "첨부 안 됨: b.txt"
    assert rig.front == 11
    assert "restore_clip" in rig.actions
    assert (22, str(f1)) in cp._attached_at and (22, str(f2)) not in cp._attached_at


def test_attach_behind_cannot_activate_returns_not_front(rig, tmp_path):
    f = tmp_path / "memo.txt"
    f.write_text("hi", encoding="utf-8")
    rig.can_activate = False
    assert cp.attach_behind(22, [str(f)]) == cp.NOT_FRONT
    assert "ctrl_v" not in rig.actions
    assert "restore_clip" in rig.actions


def test_attach_behind_switched_window_before_paste_aborts(rig, tmp_path):
    f = tmp_path / "memo.txt"
    f.write_text("hi", encoding="utf-8")
    rig.switch_before_paste = True
    why = cp.attach_behind(22, [str(f)])
    assert why == "붙이기 전에 다른 창으로 넘어감"
    assert cp._typing_interrupted[22] is True
    assert "ctrl_v" not in rig.actions
    assert "restore_clip" in rig.actions


def test_attach_behind_iconic_or_no_input_returns_need_front(rig, tmp_path):
    f = tmp_path / "memo.txt"
    f.write_text("hi", encoding="utf-8")
    rig.iconic = True
    assert cp.attach_behind(22, [str(f)]) == cp.NEED_FRONT
    assert rig.actions == []
    rig.iconic = False
    rig.has_input = False
    assert cp.attach_behind(22, [str(f)]) == cp.NEED_FRONT
    assert rig.actions == []


def test_attach_behind_reuses_already_attached_chip(rig, tmp_path):
    f = tmp_path / "memo.txt"
    f.write_text("hi", encoding="utf-8")
    cp._attached_at[(22, str(f))] = cp._file_stamp(str(f))
    rig.chips = ["memo.txt"]
    assert cp.attach_behind(22, [str(f)]) == ""
    assert rig.actions == []


def test_attach_behind_paste_exception_restores_clipboard_and_fg(rig, tmp_path):
    f = tmp_path / "memo.txt"
    f.write_text("hi", encoding="utf-8")
    rig.raise_on_paste = True
    assert cp.attach_behind(22, [str(f)]) == cp.NEED_FRONT
    assert rig.front == 11
    assert "restore_clip" in rig.actions


def test_snapshot_and_restore_clipboard_roundtrip(monkeypatch):
    state = {"seq": 10, "data": {cp.win32con.CF_UNICODETEXT: "안녕", cp.win32con.CF_BITMAP: 123, cp.win32con.CF_HDROP: ("C:/a.txt",)}}
    written = {}

    monkeypatch.setattr(cp, "_open_clipboard", lambda: None)
    monkeypatch.setattr(cp.win32clipboard, "CloseClipboard", lambda: None)
    monkeypatch.setattr(cp.win32clipboard, "EmptyClipboard", lambda: written.clear())
    monkeypatch.setattr(cp.win32clipboard, "GetClipboardSequenceNumber", lambda: state["seq"])
    monkeypatch.setattr(cp.win32clipboard, "GetClipboardData", lambda fmt: state["data"][fmt])
    monkeypatch.setattr(cp.win32clipboard, "SetClipboardText", lambda t, fmt: written.__setitem__(fmt, t))
    monkeypatch.setattr(cp.win32clipboard, "SetClipboardData", lambda fmt, d: written.__setitem__(fmt, d))

    def enum_fmt(prev):
        keys = list(state["data"].keys())
        if prev == 0:
            return keys[0]
        idx = keys.index(prev)
        return keys[idx + 1] if idx + 1 < len(keys) else 0

    monkeypatch.setattr(cp.win32clipboard, "EnumClipboardFormats", enum_fmt)
    snap = cp._snapshot_clipboard()
    assert [f for f, _ in snap] == [cp.win32con.CF_UNICODETEXT, cp.win32con.CF_HDROP]   # GDI 비트맵은 건너뜀
    assert cp._restore_clipboard(snap, 999) is False   # seq 다르면 덮지 않음
    assert cp._restore_clipboard(snap, 10) is True
    assert written[cp.win32con.CF_UNICODETEXT] == "안녕"
    assert isinstance(written[cp.win32con.CF_HDROP], bytes)


def test_reply_with_files_uses_attach_behind_and_never_retries_after_send(monkeypatch, tmp_path):
    f = tmp_path / "doc.hwpx"
    f.write_bytes(b"zip")
    calls = []
    old_calls = []
    monkeypatch.setattr(cp, "QUIET_SEND", True)
    monkeypatch.setattr(cp, "page_url", lambda _h: URL)
    monkeypatch.setattr(cp, "extract_chat_url", lambda u: u)
    monkeypatch.setattr(cp, "dismiss_popups", lambda _h: [])
    monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
    monkeypatch.setattr(cp, "run_in_claude_tab", lambda _h, go: go())
    monkeypatch.setattr(cp, "attach_behind", lambda _h, files: calls.append(("attach", list(files))) or "")
    monkeypatch.setattr(cp, "send_behind", lambda _h, _t, send=True: calls.append("send") or False)
    monkeypatch.setattr(cp, "type_and_send", lambda *a, **k: old_calls.append(1) or True)
    monkeypatch.setattr(cp, "confirm_signal", lambda *a, **k: None)
    cp._typing_interrupted.clear()
    cp._typing_why[22] = "보내기 단추가 남음(글은 칸에 있음)"

    mgr = _bare_manager()
    mgr._note_hands = mgr._watch_sent_window = mgr.mark_chat_active_for_title = lambda *_a: None
    mgr.set_work_chat = lambda *_a: None
    assert mgr.reply_from_dashboard(22, TEXT, URL, files=[str(f)]) is False
    assert calls == [("attach", [str(f)]), "send"] and not old_calls


def test_assign_behind_attaches_files_and_does_not_fallback_after_send_error(monkeypatch, tmp_path):
    f = tmp_path / "doc.hwpx"
    f.write_bytes(b"zip")
    from test_assign_behind_287 import _screen, _assign
    mgr, seen = _screen(monkeypatch, [RuntimeError("누른 뒤 오류")], url=PROJECT)
    attached = []
    monkeypatch.setattr(cp, "attach_behind", lambda _h, files: attached.extend(files) or "")
    ok, why = _assign(mgr, "ask", files=[str(f)])
    assert attached == [str(f)]
    assert ok is False and why not in (cp.NEED_FRONT, cp.INTERRUPTED)
    assert seen["old"] == [] and seen["sent"] == 1
