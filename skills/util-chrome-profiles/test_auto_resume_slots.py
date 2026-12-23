"""ISSUE-187 조각 4: 자리 비우기 · 못 이은 계정 한 번 더 (실제 Manager 기준)."""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta

import pytest

import auto_resume
import chrome_profiles as cp
import failure_watch
import send_queue
import state_log
from test_chrome_profiles_ui import _make_manager, qapp  # noqa: F401

CHAT_1 = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
CHAT_2 = "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"
CHAT_3 = "https://claude.ai/chat/33333333-3333-3333-3333-333333333333"
FINISHED_TEXT = "작업을 완료했습니다. 더 할 일이 있으면 말씀해 주세요."
ASKING_TEXT = "어느 방식으로 진행할까요? 1번과 2번 중 골라 주세요."


class _SyncPool:
    def start(self, job):
        job.run()


class _FakeValuePattern:
    def __init__(self, value):
        self.Value = value


class _FakeEdit:
    def __init__(self, value="", name="", help_text="", aria=""):
        self._value = value
        self.Name = name
        self.HelpText = help_text
        self.AriaProperties = aria

    def GetValuePattern(self):
        return _FakeValuePattern(self._value)


def _setup_mgr(tmp_path, monkeypatch, qapp_inst):  # noqa: ARG001
    failure_watch.reset()
    cp.reset_confirm_signals()
    m = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(cp, "data_dir", lambda _skill: tmp_path)
    monkeypatch.setattr(state_log, "state_dir", lambda: tmp_path / "state")
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 120.0)
    monkeypatch.setattr(cp, "is_foreground_window", lambda _h: False)
    monkeypatch.setattr(cp.QThreadPool, "globalInstance", staticmethod(lambda: _SyncPool()))
    monkeypatch.setattr(m, "save", lambda: None)
    monkeypatch.setattr(m, "notify", lambda *_a, **_kw: None)
    monkeypatch.setattr(m, "launch_next", lambda: None)
    m.writer_role = True
    m.cfg["closed_states"] = {}
    def _test_auto_log(title, lines):
        with open(tmp_path / "automation.log", "a", encoding="utf-8") as f:
            f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {title}\n" + "".join(f"  {x}\n" for x in lines))
        failure_watch.note(title, lines)
    monkeypatch.setattr(cp, "automation_log", _test_auto_log)
    return m


def _add_win(mgr, hwnd: int, key: str, text: str, still_since: float, *,
             url: str = CHAT_1, status: str = "끝남", streaming: bool = False,
             who: str = "Claude"):
    mgr.windows[hwnd] = {"key": key, "folder": key, "chat_url": url}
    mgr.replies[hwnd] = {
        "chat": {"messages": [{"who": who, "text": text}], "streaming": streaming},
        "status": status,
        "last_text": text,
        "seen": still_since,
        "sleeping": False,
        "still_since": still_since,
    }


def _add_closed(mgr, sid: str, url: str = CHAT_1, state: str = "interrupted"):
    mgr.cfg.setdefault("closed_states", {})[sid] = {
        "state": state,
        "at": (datetime.now() - timedelta(minutes=15)).isoformat(timespec="minutes"),
        "resume": (datetime.now() - timedelta(minutes=5)).isoformat(timespec="minutes"),
        "url": url,
        "title": "작업",
    }


def test_auto_counts_all_open_windows(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        monkeypatch.setattr(mgr, "pc_limit", lambda name, default: 3 if name == "max_windows" else default)
        monkeypatch.setattr(mgr, "front_target", lambda _k: False)
        now = time.time()
        _add_win(mgr, 101, "Profile 10", FINISHED_TEXT, now - 900)
        _add_win(mgr, 102, "Profile 11", FINISHED_TEXT, now - 900)
        mgr.launch_queue = [("Profile 12", CHAT_2, True)]

        mgr.profiles["Profile 1"] = "계정1"
        mgr.profile_info["Profile 1"] = {"sid": "acct:1@example.com", "name": "계정1", "folder": "Profile 1"}
        _add_closed(mgr, "acct:1@example.com", CHAT_3)

        # 이미 열린 창 2 + 뜨는 중 1 = 3 (limit=3) -> solo 여도 저절로 이어서는 못 연다
        mgr.resume_accounts([("Profile 1", CHAT_3)], continue_interrupted=True, force=False, auto=True)
        assert not any(q[0] == "Profile 1" for q in mgr.launch_queue)
        assert "Profile 1" not in mgr.solo_launch
        assert "Profile 1" not in mgr.pending_continue
    finally:
        mgr.close()


def test_button_resume_counts_as_before(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        monkeypatch.setattr(mgr, "pc_limit", lambda name, default: 2 if name == "max_windows" else default)
        now = time.time()
        _add_win(mgr, 101, "Profile 10", FINISHED_TEXT, now - 900)
        _add_win(mgr, 102, "Profile 11", FINISHED_TEXT, now - 900)
        mgr.profiles["Profile 1"] = "계정1"
        mgr.profile_info["Profile 1"] = {"sid": "acct:1@example.com", "name": "계정1", "folder": "Profile 1"}
        _add_closed(mgr, "acct:1@example.com", CHAT_3)

        # 단추로 한 1개 이어서는 기존처럼 창 제한 없이 solo_launch 로 바로 연다
        mgr.resume_accounts([("Profile 1", CHAT_3)], continue_interrupted=True, force=True, auto=False)
        assert any(q[0] == "Profile 1" for q in mgr.launch_queue)
        assert "Profile 1" in mgr.solo_launch
        assert "Profile 1" in mgr.pending_continue
    finally:
        mgr.close()


def test_closes_oldest_finished_when_full(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        now = time.time()
        monkeypatch.setattr(mgr, "pc_limit", lambda name, default: 2 if name == "max_windows" else default)
        monkeypatch.setattr(mgr, "front_target", lambda k: k in ("Profile 10", "Profile 11"))
        mgr.profiles["Profile 10"] = "오래된창"
        mgr.profiles["Profile 11"] = "최근창"
        _add_win(mgr, 101, "Profile 10", FINISHED_TEXT, now - 1800, url=CHAT_1)
        _add_win(mgr, 102, "Profile 11", FINISHED_TEXT, now - 900, url=CHAT_2)

        # 자리표시 글만 있는 입력칸은 빈 칸("")으로 취급
        monkeypatch.setattr(
            cp, "find_input",
            lambda _h: (_FakeEdit(value="오늘 어떤 도움을 드릴까요?", help_text="오늘 어떤 도움을 드릴까요?"), "입력칸"),
        )
        closed = []
        signals = []
        monkeypatch.setattr(mgr, "close_now", lambda targets: closed.extend(targets))
        monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text, kw)))

        mgr._free_slots(1, now=now)
        assert closed == [101]
        assert any(issue == 187 and "끝난 창 닫아 자리 비움" in text and "오래된창" in text and kw.get("cooldown") == 0
                   for issue, text, kw in signals)
    finally:
        mgr.close()


def test_question_draft_unreadable_foreground_not_closed(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        now = time.time()
        monkeypatch.setattr(mgr, "front_target", lambda k: k != "Profile 개인")
        monkeypatch.setattr(cp, "is_foreground_window", lambda h: h == 204)
        mgr.profiles["Profile 201"] = "질문창"
        mgr.profiles["Profile 202"] = "쓰던글창"
        mgr.profiles["Profile 203"] = "못읽음창"
        mgr.profiles["Profile 204"] = "앞창"
        mgr.profiles["Profile 205"] = "차례창"
        mgr.profiles["Profile 206"] = "보낼답창"
        mgr.profiles["Profile 207"] = "이어서중창"
        mgr.profiles["Profile 개인"] = "개인창"
        mgr.profiles["Profile 209"] = "닫힐창"

        mgr.profile_info["Profile 205"] = {"sid": "acct:lineup@example.com", "name": "차례창", "folder": "Profile 205"}
        mgr.cfg["todo_items"] = {"T1": {"text": "다음 일", "state": "todo", "queue_sid": "acct:lineup@example.com", "queue_no": 1}}

        rq = send_queue.SendQueue()
        rq.add(CHAT_3, 206, "Profile 206", "보낼답창", "답장입니다", now)
        mgr.send_queue = rq
        mgr.pending_continue["Profile 207"] = now + 60

        _add_win(mgr, 201, "Profile 201", ASKING_TEXT, now - 2000, status="내 답 필요")
        _add_win(mgr, 202, "Profile 202", FINISHED_TEXT, now - 2000)
        _add_win(mgr, 203, "Profile 203", FINISHED_TEXT, now - 2000)
        _add_win(mgr, 204, "Profile 204", FINISHED_TEXT, now - 2000)
        _add_win(mgr, 205, "Profile 205", FINISHED_TEXT, now - 2000)
        _add_win(mgr, 206, "Profile 206", FINISHED_TEXT, now - 2000, url=CHAT_3)
        _add_win(mgr, 207, "Profile 207", FINISHED_TEXT, now - 2000)
        _add_win(mgr, 208, "Profile 개인", FINISHED_TEXT, now - 2000)
        _add_win(mgr, 209, "Profile 209", FINISHED_TEXT, now - 1500)

        def fake_find_input(hwnd):
            if hwnd == 202:
                return (_FakeEdit(value="쓰던 초안 있음", help_text="메시지 입력"), "입력칸")
            if hwnd == 203:
                return None  # 못 읽음
            return (_FakeEdit(value=""), "입력칸")

        monkeypatch.setattr(cp, "find_input", fake_find_input)
        closed = []
        monkeypatch.setattr(mgr, "close_now", lambda targets: closed.extend(targets))

        mgr._free_slots(5, now=now)
        assert closed == [209]
    finally:
        mgr.close()


def test_rechecks_before_closing(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        now = time.time()
        monkeypatch.setattr(mgr, "front_target", lambda _k: True)
        for idx, k in enumerate(("Profile 10", "Profile 11", "Profile 12", "Profile 13"), start=10):
            mgr.profiles[k] = f"계정{idx}"
        _add_win(mgr, 301, "Profile 10", FINISHED_TEXT, now - 1800)
        _add_win(mgr, 302, "Profile 11", FINISHED_TEXT, now - 1700)
        _add_win(mgr, 303, "Profile 12", FINISHED_TEXT, now - 1600)

        state = {"fg": False, "idle": 120.0}
        monkeypatch.setattr(cp, "is_foreground_window", lambda h: state["fg"] and h == 301)
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: state["idle"])

        def fake_find_input(hwnd):
            # 읽는 사이에 301 은 앞 창으로, 302 는 답하는 중으로 바뀐다
            if hwnd == 301:
                state["fg"] = True
            if hwnd == 302:
                mgr.replies[302]["status"] = "답하는 중"
                mgr.replies[302]["chat"]["streaming"] = True
            return (_FakeEdit(value=""), "입력칸")

        monkeypatch.setattr(cp, "find_input", fake_find_input)
        closed = []
        monkeypatch.setattr(mgr, "close_now", lambda targets: closed.extend(targets))

        mgr._free_slots(3, now=now)
        assert closed == [303]

        # 읽고 돌아온 뒤 사용자가 손을 댄 경우(손 뗌 해제)에는 하나도 안 닫는다
        closed.clear()
        _add_win(mgr, 304, "Profile 13", FINISHED_TEXT, now - 1800)

        def touch_during_read(_hwnd):
            state["idle"] = 1.0
            return (_FakeEdit(value=""), "입력칸")

        monkeypatch.setattr(cp, "find_input", touch_during_read)
        mgr._free_slots(1, now=now)
        assert closed == []
    finally:
        mgr.close()


def test_waits_without_cooldown_when_no_room(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        now = time.time()
        monkeypatch.setattr(mgr, "pc_limit", lambda name, default: 1 if name == "max_windows" else default)
        monkeypatch.setattr(mgr, "front_target", lambda _k: False)
        monkeypatch.setattr(mgr, "group_of_key", lambda _k: "수업 비서")
        mgr.profiles["Profile 1"] = "계정1"
        mgr.profile_info["Profile 1"] = {"sid": "acct:1@example.com", "name": "계정1", "folder": "Profile 1"}
        _add_win(mgr, 401, "Profile 9", ASKING_TEXT, now - 1800, status="내 답 필요")
        _add_closed(mgr, "acct:1@example.com", CHAT_2, state="interrupted")

        logs = []
        def _log_and_watch(title, lines):
            logs.append((title, lines))
            failure_watch.note(title, lines)

        monkeypatch.setattr(cp, "automation_log", _log_and_watch)

        mgr._run_auto_resume(now)
        # 자리 없음으로 못 열었으니 소진 기록·쿨다운을 남기지 않는다
        rec = mgr.cfg["closed_states"]["acct:1@example.com"]
        assert "tried" not in rec
        assert "opened" not in rec
        assert mgr._auto_resume_cooldown.ok("acct:1@example.com", now)
        assert "Profile 1" not in mgr._auto_resume_started
        cd_file = state_log.state_dir() / "auto_resume.json"
        if cd_file.exists():
            assert "acct:1@example.com" not in json.loads(cd_file.read_text(encoding="utf-8"))

        wait_logs = [t for t, _l in logs if t == "저절로 이어서 — 자리 없음 1개 기다림 (ISSUE-187)"]
        assert len(wait_logs) == 1

        # 같은 수로 다음 차례가 돌아도 중복 로그를 찍지 않는다
        mgr._run_auto_resume(now + 60)
        wait_logs = [t for t, _l in logs if t == "저절로 이어서 — 자리 없음 1개 기다림 (ISSUE-187)"]
        assert len(wait_logs) == 1
    finally:
        mgr.close()


def test_failed_once_retries_once(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        now = time.time()
        mgr.profiles["Profile 1"] = "계정1"
        mgr.profile_info["Profile 1"] = {"sid": "acct:1@example.com", "name": "계정1", "folder": "Profile 1"}
        _add_closed(mgr, "acct:1@example.com", CHAT_1, state="interrupted")
        _add_win(mgr, 501, "Profile 1", "끊긴 대화", now - 60, url=CHAT_1, status="끝남")

        logs = []
        timers = []
        dispatched = []
        def _log_and_watch(title, lines):
            logs.append((title, lines))
            failure_watch.note(title, lines)

        monkeypatch.setattr(cp, "automation_log", _log_and_watch)
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: timers.append((ms, fn)))
        monkeypatch.setattr(mgr, "_dispatch_resume_read", lambda h: dispatched.append(h))
        monkeypatch.setattr(mgr, "run_group_mode", lambda *_a, **_kw: ([], ["계정1 — 입력칸에 못 넣음 (계속 단추 없음)"]))
        monkeypatch.setattr(cp, "near_last_button_names", lambda *_a, **_kw: ["계속"])

        mgr._start_resume_session(["Profile 1"], urls={"Profile 1": CHAT_1})
        mgr.resume_session["active"].add("Profile 1")

        # 첫 실패: 5초 뒤 한 번 더 예약, 붉은 줄(failure_watch) 안 뜸
        mgr._run_resume_typing({"key": "Profile 1", "hwnd": 501, "label": "계정1", "before_count": 1})
        assert any(t == "이어서 한 번 더 (ISSUE-187)" for t, _l in logs)
        assert not failure_watch.active()
        assert mgr.resume_session is not None
        assert "Profile 1" in mgr.resume_session["active"]
        assert mgr.resume_session["counts"] == {"ok": 0, "none": 0, "fail": 0}
        assert len(timers) == 1 and timers[0][0] == 5000

        # 5초 뒤 타이머 실행 → 새로 고침 없이 다시 읽음
        timers[0][1]()
        assert dispatched == [501]
        assert "Profile 1" in mgr.pending_continue

        # 두 번째 시도에서 성공
        mgr._resume_finish("Profile 1", "단추 누름", label="계정1")
        assert mgr.resume_session is None
        assert not failure_watch.active()
    finally:
        mgr.close()


def test_unknown_send_not_repeated(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        now = time.time()
        mgr.profiles["Profile 1"] = "계정1"
        mgr.profile_info["Profile 1"] = {"sid": "acct:1@example.com", "name": "계정1", "folder": "Profile 1"}
        _add_closed(mgr, "acct:1@example.com", CHAT_1, state="interrupted")
        _add_win(mgr, 601, "Profile 1", "끊긴 대화", now - 60, url=CHAT_1, status="끝남")

        timers = []
        logs = []
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: timers.append((ms, fn)))
        def _log_and_watch(title, lines):
            logs.append((title, lines))
            failure_watch.note(title, lines)

        monkeypatch.setattr(cp, "automation_log", _log_and_watch)
        monkeypatch.setattr(mgr, "_dispatch_resume_read", lambda _h: None)
        monkeypatch.setattr(cp, "is_streaming", lambda _h: False)

        mgr._start_resume_session(["Profile 1"], urls={"Profile 1": CHAT_1})
        mgr.resume_session["active"].add("Profile 1")
        mgr._watch_resume_reply("Profile 1", 601, "계정1", 1, "다음",
                                in_session=True, one_by_one_active=False)

        # 글 넣고 Enter 뒤 20초 답 시작 미확인 = 보냈는지 모름 -> 다시 보내지 않는다
        mgr._check_resume_reply_watch(now=time.time() + 25.0)
        assert not timers
        assert not any(t == "이어서 한 번 더 (ISSUE-187)" for t, _l in logs)
        assert mgr.resume_session is None
    finally:
        mgr.close()


def test_second_failure_shows_failure_line(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        now = time.time()
        mgr.profiles["Profile 1"] = "계정1 (user@example.com)"
        mgr.profile_info["Profile 1"] = {"sid": "acct:1@example.com", "name": "계정1", "folder": "Profile 1"}
        _add_closed(mgr, "acct:1@example.com", CHAT_1, state="interrupted")
        long_tail = "앞부분 " * 120 + "마지막_화면_글_확인_토큰"
        _add_win(mgr, 701, "Profile 1", long_tail, now - 60, url=CHAT_1, status="끝남")

        timers = []
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: timers.append((ms, fn)))
        monkeypatch.setattr(cp, "near_last_button_names", lambda *_a, **_kw: ["계속", "user@example.com"])
        monkeypatch.setattr(mgr, "_dispatch_resume_read", lambda _h: None)

        mgr._start_resume_session(["Profile 1"], urls={"Profile 1": CHAT_1})
        mgr.resume_session["active"].add("Profile 1")

        # 첫 실패: 붉은 줄 없음, resume_failures.log 아직 없음
        mgr._resume_finish("Profile 1", "실패", label="계정1 (user@example.com)",
                           reason="입력칸에 못 넣음 (계속 단추 없음)", maybe_sent=False)
        assert not failure_watch.active()
        fail_log = tmp_path / "resume_failures.log"
        assert not fail_log.exists()

        # 두 번째 실패: 붉은 줄 뜸(_failure_name 일치) + resume_failures.log 에 단추·화면 끝 600자
        timers[0][1]()
        mgr._resume_finish("Profile 1", "실패", label="계정1 (user@example.com)",
                           reason="입력칸에 못 넣음 (계속 단추 없음)", maybe_sent=False)
        active = failure_watch.active()
        assert len(active) == 1
        assert active[0]["names"] == [mgr._failure_name("Profile 1")]
        assert active[0]["feature"] == "이어서"

        assert fail_log.is_file()
        content = fail_log.read_text(encoding="utf-8")
        assert "계속" in content
        assert "@example.com" not in content
        assert "마지막_화면_글_확인_토큰" in content
        # 대화 글이 automation.log 에는 없어야 함
        auto_log = tmp_path / "automation.log"
        if auto_log.exists():
            assert "마지막_화면_글_확인_토큰" not in auto_log.read_text(encoding="utf-8")

        # 200KB 넘으면 앞을 자름 (UTF-8 경계 유지)
        fail_log.write_bytes(("가" * 75_000).encode("utf-8"))  # 약 225KB
        cp._append_resume_failure_log("계정1", "테스트", ["계속"], "끝부분확인", log_path=fail_log)
        raw_bytes = fail_log.read_bytes()
        assert len(raw_bytes) <= cp.RESUME_FAILURES_MAX_BYTES
        decoded = raw_bytes.decode("utf-8")
        assert "끝부분확인" in decoded
    finally:
        mgr.close()


def test_counts_each_account_once(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        now = time.time()
        for idx in (1, 2):
            key = f"Profile {idx}"
            mgr.profiles[key] = f"계정{idx}"
            mgr.profile_info[key] = {"sid": f"acct:{idx}@example.com", "name": f"계정{idx}", "folder": key}
            _add_closed(mgr, f"acct:{idx}@example.com", CHAT_1 if idx == 1 else CHAT_2, state="interrupted")
            _add_win(mgr, 800 + idx, key, "끊긴 대화", now - 60, url=CHAT_1 if idx == 1 else CHAT_2, status="끝남")

        logs = []
        timers = []
        def _log_and_watch(title, lines):
            logs.append((title, lines))
            failure_watch.note(title, lines)

        monkeypatch.setattr(cp, "automation_log", _log_and_watch)
        monkeypatch.setattr(cp.QTimer, "singleShot", lambda ms, fn: timers.append((ms, fn)))
        monkeypatch.setattr(mgr, "_dispatch_resume_read", lambda _h: None)
        monkeypatch.setattr(cp, "near_last_button_names", lambda *_a, **_kw: ["계속"])

        mgr._start_resume_session(["Profile 1", "Profile 2"],
                                  urls={"Profile 1": CHAT_1, "Profile 2": CHAT_2})
        mgr.resume_session["active"].update({"Profile 1", "Profile 2"})

        # 계정1: 첫 실패 → 재시도 → 성공 (성공 1)
        mgr._resume_finish("Profile 1", "실패", label="계정1", reason="대화를 못 읽음", maybe_sent=False)
        # 계정2: 첫 실패 → 재시도 → 실패 (못 함 1)
        mgr._resume_finish("Profile 2", "실패", label="계정2", reason="누를 단추 없음", maybe_sent=False)

        assert len(timers) == 2
        timers[0][1]()
        timers[1][1]()
        mgr._resume_finish("Profile 1", "단추 누름", label="계정1")
        mgr._resume_finish("Profile 2", "실패", label="계정2", reason="누를 단추 없음", maybe_sent=False)

        summary = [t for t, _l in logs if t.startswith("소진 이어서 끝 — ")]
        assert len(summary) == 1
        assert "성공 1 · 이어 갈 것 없음 0 · 못 함 1" in summary[0]
        assert mgr.resume_session is None
    finally:
        mgr.close()
