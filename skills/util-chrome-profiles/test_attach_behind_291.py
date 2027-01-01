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
        self.pre_chips = []
        self.iconic = False
        self.has_input = True
        self.idle = 9.0
        self.can_activate = True
        self.focus_results = []
        self.switch_before_paste = False
        self.user_copied_during_wait = False
        self.user_picked = False
        self.raise_on_paste = False
        self.restored_clip = None
        self.paste_at = None
        self.clip_restore_at = None
        self.first_chip_check_at = None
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
        self.actions.append("wait_focus")
        if self.switch_before_paste:
            self.front = 99
        if self.focus_results:
            return self.focus_results.pop(0)
        return True

    def _set_files(self, paths):
        self.actions.append(("set_files", list(paths)))
        self.seq += 1

    def _restore(self, snap, expected_seq):
        if self.seq != expected_seq:
            self.actions.append("skip_restore_clip")
            return False
        self.restored_clip = snap
        self.clip_restore_at = self.now
        self.seq += 1
        self.actions.append("restore_clip")
        return True

    def _paste(self):
        if self.raise_on_paste:
            raise RuntimeError("boom")
        self.paste_at = self.now
        self.actions.append("ctrl_v")
        if self.user_copied_during_wait:
            self.seq += 1

    def _attached(self, _hwnd, names):
        if "ctrl_v" in self.actions and self.first_chip_check_at is None:
            self.first_chip_check_at = self.now
        visible = set(self.pre_chips)
        if "ctrl_v" in self.actions:
            visible.update(self.chips)
        return [n for n in names if n in visible]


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
    assert cp._typing_interrupted[22] is True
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
    rig.pre_chips = ["memo.txt"]
    assert cp.attach_behind(22, [str(f)]) == ""
    assert rig.actions == []


def test_attach_behind_skips_late_chip_even_without_attached_at(rig, tmp_path):
    """앞 시도가 시간 초과돼 _attached_at 에 없어도 늦게 뜬 칩은 다시 붙이지 않는다."""
    f1 = tmp_path / "a.txt"
    f2 = tmp_path / "b.txt"
    f1.write_text("1", encoding="utf-8")
    f2.write_text("2", encoding="utf-8")
    rig.pre_chips = ["a.txt", "b.txt"]
    assert cp.attach_behind(22, [str(f1), str(f2)]) == ""
    assert rig.actions == []
    # 부분 늦은 칩이면 없는 파일만 붙인다
    rig.pre_chips = ["a.txt"]
    rig.chips = ["b.txt"]
    cp._attached_at.clear()
    assert cp.attach_behind(22, [str(f1), str(f2)]) == ""
    assert ("set_files", [str(f2)]) in rig.actions
    assert (22, str(f1)) in cp._attached_at and (22, str(f2)) in cp._attached_at


def test_attach_behind_restores_clipboard_about_1s_after_paste_before_chip_wait(rig, tmp_path):
    """클립보드는 칩 기다림(30~90초)이 아니라 붙여넣기 1초쯤 뒤에 바로 복원한다."""
    f = tmp_path / "slow.txt"
    f.write_text("hi", encoding="utf-8")
    rig.chips = []
    assert cp.attach_behind(22, [str(f)], timeout=30.0) == "첨부 안 됨: slow.txt"
    assert rig.clip_restore_at is not None and rig.paste_at is not None
    assert rig.first_chip_check_at is not None
    assert 0.9 <= rig.clip_restore_at - rig.paste_at <= 1.5
    assert rig.clip_restore_at <= rig.first_chip_check_at


def test_attach_behind_retries_focus_once_and_aborts_without_paste_if_still_unfocused(rig, tmp_path):
    """_wait_focus 가 False 면 한 번 더 초점을 주고, 그래도 아니면 Ctrl+V 없이 INTERRUPTED."""
    f = tmp_path / "memo.txt"
    f.write_text("hi", encoding="utf-8")
    # 두 번 다 실패 → 누르지 않고 중단
    rig.focus_results = [False, False]
    why = cp.attach_behind(22, [str(f)])
    assert why == "입력칸에 초점을 못 줌"
    assert cp._typing_interrupted[22] is True
    assert "ctrl_v" not in rig.actions
    assert rig.actions.count("focus") == 2 and rig.actions.count("wait_focus") == 2
    assert "restore_clip" in rig.actions and rig.front == 11
    # 두 번째에 초점 성공 → 붙여넣기 진행
    rig.actions.clear()
    rig.focus_results = [False, True]
    rig.chips = ["memo.txt"]
    cp._typing_interrupted.clear()
    assert cp.attach_behind(22, [str(f)]) == ""
    assert rig.actions.count("focus") == 2 and rig.actions.count("ctrl_v") == 1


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
    monkeypatch.setattr(cp, "attach_behind", lambda _h, files, timeout=90: calls.append(("attach", list(files))) or "")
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
    monkeypatch.setattr(cp, "attach_behind", lambda _h, files, timeout=90: attached.extend(files) or "")
    ok, why = _assign(mgr, "ask", files=[str(f)])
    assert attached == [str(f)]
    assert ok is False and why not in (cp.NEED_FRONT, cp.INTERRUPTED)
    assert seen["old"] == [] and seen["sent"] == 1


def test_assign_behind_not_front_returns_none_and_wait_new_chat_falls_back(monkeypatch, tmp_path):
    """글을 잃는 길 ①: attach_behind 가 NOT_FRONT 면 None 으로 돌려 옛 길(front=True)로 이어 간다."""
    f = tmp_path / "doc.hwpx"
    f.write_bytes(b"zip")
    from test_assign_behind_287 import _screen
    mgr, seen = _screen(monkeypatch, [True], url=PROJECT)
    waits, kept = [], []
    mgr.when_idle = lambda _h, fn, **k: waits.append((fn, k))
    mgr.defer_assign_message = lambda h, g, t: kept.append((h, g, t))

    def fake_attach(h, files, timeout=90):
        cp._typing_why[h] = cp.NOT_FRONT
        return cp.NOT_FRONT

    monkeypatch.setattr(cp, "attach_behind", fake_attach)
    # 직접 호출 시 None
    assert mgr._assign_behind(22, "class-id", TEXT, files=[str(f)])[0] is None
    # 진짜 wait_new_chat 통과: 처음 1.5초 → NOT_FRONT → 20초 옛 길로 보냄
    mgr.wait_new_chat(22, "g", "제목", TEXT, "수업", [str(f)])
    fn, k = waits.pop(0)
    assert k["idle_seconds"] == cp.QUIET_HANDS_SEC
    fn()
    fn, k = waits.pop(0)
    assert k["idle_seconds"] == cp.QUIET_IDLE and seen["old"] == [] and not kept
    fn()
    assert "앞으로 꺼내 보냄" in seen["old"] and not kept


def test_wait_new_chat_chips_missing_retries_4_times_then_defers(monkeypatch, tmp_path):
    """글을 잃는 길 ②(새 대화): '첨부 안 됨'은 30초 대기로 4번까지 다시 하고 끝내 안 되면 적어 둔 일로."""
    f = tmp_path / "doc.hwpx"
    f.write_bytes(b"zip")
    from test_assign_behind_287 import _screen
    mgr, seen = _screen(monkeypatch, [True], url=PROJECT)
    waits, kept, timeouts = [], [], []
    mgr.when_idle = lambda _h, fn, **k: waits.append((fn, k))
    mgr.defer_assign_message = lambda h, g, t: kept.append((h, g, t))

    def fake_attach(h, files, timeout=90):
        timeouts.append(timeout)
        cp._typing_why[h] = "첨부 안 됨: doc.hwpx"
        cp._typing_interrupted[h] = True
        return "첨부 안 됨: doc.hwpx"

    monkeypatch.setattr(cp, "attach_behind", fake_attach)
    mgr.wait_new_chat(22, "g", "제목", TEXT, "수업", [str(f)])
    while waits:
        fn, k = waits.pop(0)
        assert k["idle_seconds"] == cp.QUIET_HANDS_SEC
        fn()
    assert timeouts == [30, 30, 30, 90]
    assert seen["sent"] == 0 and seen["old"] == []
    assert kept == [(22, "g", TEXT)]


def test_wait_new_chat_missing_file_does_not_retry_and_defers(monkeypatch, tmp_path):
    """'파일이 없음'은 다시 하지 않고 까닭을 알린 뒤 적어 둔 일로 남긴다."""
    missing = tmp_path / "없음.hwpx"
    from test_assign_behind_287 import _screen
    mgr, seen = _screen(monkeypatch, [True], url=PROJECT)
    waits, kept, calls = [], [], []
    mgr.when_idle = lambda _h, fn, **k: waits.append((fn, k))
    mgr.defer_assign_message = lambda h, g, t: kept.append((h, g, t))

    def fake_attach(h, files, timeout=90):
        calls.append(timeout)
        why = "파일이 없음: 없음.hwpx"
        cp._typing_why[h] = why
        return why

    monkeypatch.setattr(cp, "attach_behind", fake_attach)
    mgr.wait_new_chat(22, "g", "제목", TEXT, "수업", [str(missing)])
    waits.pop(0)[0]()
    assert calls == [30] and waits == []
    assert any("파일이 없음" in text for text, _ in seen["notes"])
    assert kept == [(22, "g", TEXT)]


def test_reply_until_sent_chips_missing_retries_then_defers_and_missing_file_defers(monkeypatch, tmp_path):
    """글을 잃는 길 ②(답): '첨부 안 됨' 4번 후 보존, '파일이 없음'은 즉시 알리고 보존."""
    f = tmp_path / "doc.hwpx"
    f.write_bytes(b"zip")
    monkeypatch.setattr(cp, "QUIET_SEND", True)
    monkeypatch.setattr(cp, "page_url", lambda _h: URL)
    monkeypatch.setattr(cp, "extract_chat_url", lambda u: u)
    monkeypatch.setattr(cp, "dismiss_popups", lambda _h: [])
    monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
    monkeypatch.setattr(cp, "run_in_claude_tab", lambda _h, go: go())
    monkeypatch.setattr(cp, "send_behind", lambda *a, **k: (_ for _ in ()).throw(AssertionError("send_behind 불림")))
    monkeypatch.setattr(cp, "type_and_send", lambda *a, **k: (_ for _ in ()).throw(AssertionError("type_and_send 불림")))
    monkeypatch.setattr(cp, "confirm_signal", lambda *a, **k: None)

    def make_mgr():
        mgr = _bare_manager()
        mgr.windows = {22: {"key": "P1"}}
        mgr.label = lambda _h: "170"
        mgr.replies = {22: {"chat": {"messages": [{"who": "Claude", "text": "물음"}]}}}
        mgr.group_of_key = lambda _k: "g"
        mgr._note_hands = mgr._watch_sent_window = mgr.mark_chat_active_for_title = lambda *_a: None
        mgr.set_work_chat = lambda *_a: None
        waits, kept, notes = [], [], []
        mgr.when_idle = lambda _h, fn, **k: waits.append((fn, k))
        mgr.defer_assign_message = lambda h, g, t: kept.append((h, g, t))
        mgr.dashboard_note = lambda _h, text, done=True: notes.append((text, done))
        return mgr, waits, kept, notes

    # 첨부 안 됨 → 4회 시도(앞 3회는 30초, 마지막은 90초) → 보존
    timeouts = []

    def fail_chips(h, files, timeout=90):
        timeouts.append(timeout)
        cp._typing_why[h] = "첨부 안 됨: doc.hwpx"
        cp._typing_interrupted[h] = True
        return "첨부 안 됨: doc.hwpx"

    monkeypatch.setattr(cp, "attach_behind", fail_chips)
    mgr, waits, kept, _notes = make_mgr()
    mgr.reply_until_sent(22, TEXT, URL, files=[str(f)])
    while waits:
        fn, k = waits.pop(0)
        assert k["idle_seconds"] == cp.QUIET_HANDS_SEC
        fn()
    assert timeouts == [30, 30, 30, 90] and kept == [(22, "g", TEXT)]

    # 파일이 없음 → 재시도 없이 까닭 알리고 보존
    cp._typing_interrupted.clear()
    calls = []

    def fail_missing(h, files, timeout=90):
        calls.append(timeout)
        why = "파일이 없음: 없음.hwpx"
        cp._typing_why[h] = why
        return why

    monkeypatch.setattr(cp, "attach_behind", fail_missing)
    mgr, waits, kept, notes = make_mgr()
    mgr.reply_until_sent(22, TEXT, URL, files=[str(tmp_path / "없음.hwpx")])
    assert calls == [30] and waits == []
    assert any("파일이 없음" in text for text, _ in notes)
    assert kept == [(22, "g", TEXT)]
