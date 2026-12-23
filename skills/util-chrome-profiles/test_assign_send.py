"""한 줄로 일 지정하기 매니저 시험 (ISSUE-185, 조각 2).

실제 창·진짜 설정·실제 예약 작업을 건드리지 않고 대역(fake)과 tmp_path 로만 검증한다.
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime, timedelta

import assign_line as al
import chrome_profiles as cp
import failure_watch as fw
import item_links as il
import work_board as wb


def _make_manager(tmp_path, monkeypatch, *, windows=None, groups=None, profiles=None,
                  worker_names=None, worker_roles=None, pauses=None, replies=None):
    fw.reset()
    monkeypatch.setattr(cp, "data_dir", lambda _skill: tmp_path)
    monkeypatch.setattr(cp, "automation_log", lambda *a, **kw: None)
    monkeypatch.setattr(cp, "activate", lambda hwnd: True)
    mgr = cp.Manager.__new__(cp.Manager)
    cp.QMainWindow.__init__(mgr)
    mgr.cfg = {
        "todo_items": {},
        "worker_names": dict(worker_names or {}),
        "worker_roles": dict(worker_roles or {}),
        "chat_history": {},
        "closed_states": {},
        "group_prompts": {},
    }
    mgr.profiles = dict(profiles or {
        "P1": "167 (a@example.com)",
        "P2": "182 (b@example.com)",
        "P3": "164 (c@example.com)",
    })
    mgr.windows = dict(windows if windows is not None else {
        101: {"key": "P1", "folder": "P1", "chat_url": ""},
        102: {"key": "P2", "folder": "P2", "chat_url": "https://claude.ai/chat/t69-home"},
    })
    mgr._window_title_cache = {}
    mgr.replies = dict(replies or {})
    mgr.repo_status = {}
    mgr.recent_chats = {}
    mgr.work_chats_records = {}
    mgr.chat_items = {}
    mgr.pauses = dict(pauses or {})
    mgr.pending_assign = {}
    mgr.side_bar = None
    mgr.save = lambda: None
    mgr.dashboard_note = lambda *a, **kw: None
    mgr.notify = lambda *a, **kw: None
    mgr.sid = lambda key: f"sid:{key}"
    group_map = dict(groups or {"홈페이지": ["P1", "P2"], "my-skills": ["P3"]})
    mgr.group_names = lambda: list(group_map)
    mgr.group_profile_keys = lambda g: list(group_map.get(g, ()))
    mgr.is_memo = lambda key: False
    mgr.is_claude_excluded = lambda key: False
    mgr._state = {"groups": [], "todo": []}
    mgr.recent_dashboard_state = lambda: mgr._state
    mgr.dashboard_state = lambda: mgr._state
    mgr._init_answer_flow(now=100.0)
    mgr._prepare_assign_window = lambda hwnd, url="": ""   # 실제 창 읽기는 아래 따로 시험
    return mgr


def _cleanup(mgr):
    if hasattr(mgr, "send_queue_timer"):
        mgr.send_queue_timer.stop()
    if hasattr(mgr, "_assign_timer"):
        mgr._assign_timer.stop()
    if getattr(mgr, "answer_card", None) is not None:
        mgr.answer_card.close()
    fw.reset()


def test_no_confirm_dialog(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    sent = []
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text, kw.get("cooldown"))))

    def boom_dialog(*a, **kw):
        raise AssertionError("AssignDialog 확인 창을 띄우면 안 됩니다")

    monkeypatch.setattr(cp, "AssignDialog", boom_dialog)

    def fake_run_assign(hwnd, group, item_key, title, message, send, **kw):
        sent.append((hwnd, group, item_key, title, message, send))
        mgr._last_assign_ok = True
        mgr._last_assign_error = ""
        mgr.windows[hwnd]["chat_url"] = "https://claude.ai/chat/new-1"
        mgr.pending_assign[hwnd] = {"item": item_key, "group": group, "title": title, "sent": send, "url": ""}

    mgr.run_assign = fake_run_assign
    try:
        plan = {
            "who": "167",
            "who_key": "P1",
            "group": "홈페이지",
            "where": "새 대화",
            "chat_url": "",
            "item_key": "",
            "title": "알림장 글꼴 키워 줘",
            "message": "알림장 글꼴 키워 줘",
            "mode": "send",
        }
        res = mgr.assign_line_send(plan, now=100.0)
        assert res["ok"] is True
        # 손 뗀 지 3초 미만이면 기다린다
        mgr._pump_assign_queue(now=102.0, idle_seconds=19.9)
        assert sent == []
        # 3초 이상이면 확인 창 없이 바로 보낸다
        mgr._pump_assign_queue(now=105.0, idle_seconds=20.0)
        assert len(sent) == 1
        assert sent[0][0] == 101 and sent[0][5] is True
        assert signals == [(185, "한 줄로 맡김: 167 · 누른 뒤 5초", 0)]
    finally:
        _cleanup(mgr)


def test_message_has_closing_rule_once(qapp, tmp_path, monkeypatch):
    # ASSIGN_MESSAGE 에서 놀게 하는 문구가 빠져야 한다
    assert "끝나면 다른 일을 제안하지 말고 기다려 주세요" not in il.ASSIGN_MESSAGE
    assert il.CLOSING_RULE == (
        "되돌릴 수 있는 것은 묻지 말고 추천하는 쪽으로 하고 끝에 한 줄로 알려 주세요. "
        "삭제·배포·돈·학생에게 보이는 화면만 물어봐 주세요."
    )

    mgr = _make_manager(tmp_path, monkeypatch)
    sent_messages = []
    mgr.run_assign = lambda h, g, k, t, msg, send, **kw: (
        sent_messages.append(msg),
        setattr(mgr, "_last_assign_ok", True),
        setattr(mgr, "_last_assign_error", ""),
    )
    try:
        plan = {
            "who": "167",
            "who_key": "P1",
            "group": "홈페이지",
            "where": "새 대화",
            "chat_url": "",
            "item_key": "",
            "title": "글꼴 수정",
            "message": "글꼴 키워 줘",
            "mode": "send",
        }
        mgr.assign_line_send(plan, now=100.0)
        mgr._pump_assign_queue(now=103.0, idle_seconds=20.0)
        assert len(sent_messages) == 1
        msg = sent_messages[0]
        assert msg.startswith("글꼴 키워 줘")
        assert msg.count(il.CLOSING_RULE) == 1
        assert msg.count(wb.STATUS_HINT) == 1
        assert msg.index(il.CLOSING_RULE) < msg.index(wb.STATUS_HINT)

        # 이미 CLOSING_RULE 이 들어 있는 글을 넘겨도 한 번만 붙는다
        composed_twice = il.compose_assign_message(msg, wb.STATUS_HINT)
        assert composed_twice.count(il.CLOSING_RULE) == 1
        assert composed_twice.count(wb.STATUS_HINT) == 1
    finally:
        _cleanup(mgr)


def test_together_does_not_send(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    activated = []
    monkeypatch.setattr(cp, "activate", lambda hwnd: activated.append(hwnd) or True)
    calls = []
    reply_calls = []

    mgr.run_assign = lambda h, g, k, t, msg, send, **kw: (
        calls.append((h, send, msg)),
        setattr(mgr, "_last_assign_ok", True),
        setattr(mgr, "_last_assign_error", ""),
    )
    mgr.reply_from_dashboard = lambda h, text, url, send=True, **kw: (
        reply_calls.append((h, url, send, text)),
        True,
    )[-1]
    try:
        # 새 대화 together
        mgr.assign_line_send({
            "who": "167", "who_key": "P1", "group": "홈페이지",
            "where": "새 대화", "chat_url": "", "item_key": "",
            "title": "같이 할 일", "message": "같이 할 일", "mode": "together",
        }, now=100.0)
        mgr._pump_assign_queue(now=103.0, idle_seconds=20.0)
        assert len(calls) == 1 and calls[0][0] == 101 and calls[0][1] is False

        # 하던 대화 together: 창을 앞으로 가져오고 글만 넣는다 (send=False)
        mgr.assign_line_send({
            "who": "182", "who_key": "P2", "group": "홈페이지",
            "where": "하던 대화", "chat_url": "https://claude.ai/chat/t69-home",
            "item_key": "T69", "title": "T69 이어서", "message": "T69 이어서", "mode": "together",
        }, now=110.0)
        mgr._pump_assign_queue(now=113.0, idle_seconds=20.0)
        assert len(reply_calls) == 1
        assert reply_calls[0][0] == 102
        assert reply_calls[0][1] == "https://claude.ai/chat/t69-home"
        assert reply_calls[0][2] is False
        assert 102 in activated
        assert mgr.send_queue.waiting_urls() == []
    finally:
        _cleanup(mgr)


def test_later_only_saves(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    opened = []
    mgr.open_profiles = lambda keys, **kw: opened.extend(keys)
    mgr.run_assign = lambda *a, **kw: (_ for _ in ()).throw(AssertionError("later 는 보내면 안 됨"))
    try:
        res = mgr.assign_line_send({
            "who": "", "who_key": "", "group": "홈페이지",
            "where": "적어 두기", "chat_url": "", "item_key": "",
            "title": "알림장 색 조정", "message": "알림장 색 조정", "mode": "later",
        }, now=100.0)
        assert res["ok"] is True and res["status"] == "saved"
        assert opened == []
        assert mgr.send_queue.waiting_urls() == []
        assert mgr._assign_queue == []
        todos = mgr.cfg["todo_items"]
        assert len(todos) == 1
        saved = next(iter(todos.values()))
        assert saved["state"] == "todo"
        assert saved["text"] == "알림장 색 조정"
        assert saved["group"] == "홈페이지"
    finally:
        _cleanup(mgr)


def test_closed_account_opens_then_sends_once(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(
        tmp_path, monkeypatch,
        windows={},
        groups={"홈페이지": ["P1"]},
        profiles={"P1": "167 (a@example.com)"},
    )
    opened = []
    sent = []
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text, kw.get("cooldown"))))
    mgr.open_profiles = lambda keys, **kw: opened.append(list(keys))

    def fake_run_assign(hwnd, group, item_key, title, message, send, **kw):
        sent.append((hwnd, group, send))
        mgr._last_assign_ok = True
        mgr._last_assign_error = ""
        mgr.windows[hwnd]["chat_url"] = "https://claude.ai/chat/opened-1"
        mgr.pending_assign[hwnd] = {"item": item_key, "group": group, "title": title, "sent": send, "url": ""}

    mgr.run_assign = fake_run_assign
    try:
        res = mgr.assign_line_send({
            "who": "167", "who_key": "P1", "group": "홈페이지",
            "where": "새 대화", "chat_url": "", "item_key": "T70",
            "title": "T70 수정", "message": "T70 수정해 줘", "mode": "send",
        }, now=100.0)
        assert res["ok"] is True and res["opening"] is True
        assert opened == [["P1"]]
        assert mgr._assign_timer.isActive() is True

        # 창이 아직 안 열림 — 보내지 않고 기다림, 다시 열지도 않음
        mgr._pump_assign_queue(now=120.0, idle_seconds=20.0)
        assert sent == []
        assert opened == [["P1"]]

        # 창이 열림 → 한 번만 보냄
        mgr.windows[201] = {"key": "P1", "folder": "P1", "chat_url": ""}
        mgr._pump_assign_queue(now=130.0, idle_seconds=20.0)
        mgr._pump_assign_queue(now=131.0, idle_seconds=20.0)
        mgr._pump_assign_queue(now=132.0, idle_seconds=20.0)
        assert sent == [(201, "홈페이지", True)]
        assert signals == [(185, "한 줄로 맡김: 167 · 누른 뒤 30초", 0)]
        assert mgr._assign_timer.isActive() is False
    finally:
        _cleanup(mgr)


def test_timeout_returns_to_todo(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(
        tmp_path, monkeypatch,
        windows={},
        groups={"홈페이지": ["P1"]},
        profiles={"P1": "167 (a@example.com)"},
    )
    opened = []
    mgr.open_profiles = lambda keys, **kw: opened.append(list(keys))
    mgr.run_assign = lambda *a, **kw: (_ for _ in ()).throw(AssertionError("창이 안 열렸는데 보내면 안 됨"))
    try:
        mgr.assign_line_send({
            "who": "167", "who_key": "P1", "group": "홈페이지",
            "where": "새 대화", "chat_url": "", "item_key": "T71",
            "title": "T71 긴 작업", "message": "잃으면 안 되는 한 줄 지시", "mode": "send",
        }, now=1000.0)
        # 119초에는 아직 대기
        mgr._pump_assign_queue(now=1119.0, idle_seconds=20.0)
        assert len(mgr._assign_queue) == 1
        assert fw.active(1119.0) == []

        # 2분(120초) 초과 → failure_watch '맡기기' 실패 + todo_items 로 되돌림
        mgr._pump_assign_queue(now=1120.0, idle_seconds=20.0)
        assert mgr._assign_queue == []
        active = fw.active(1120.0)
        assert any(it["feature"] == "맡기기" for it in active)
        todos = list(mgr.cfg["todo_items"].values())
        assert len(todos) == 1
        assert todos[0]["state"] == "todo"
        assert todos[0]["text"] == "잃으면 안 되는 한 줄 지시"
        assert todos[0]["group"] == "홈페이지"
    finally:
        _cleanup(mgr)


def test_unknown_result_not_resent(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    attempts = []

    def ambiguous_run_assign(hwnd, group, item_key, title, message, send, **kw):
        attempts.append((hwnd, message))
        # 결과 표시를 못 남긴 채 끝남(됐는지 모름)
        mgr._last_assign_ok = None
        mgr._last_assign_error = ""

    mgr.run_assign = ambiguous_run_assign
    try:
        mgr.assign_line_send({
            "who": "167", "who_key": "P1", "group": "홈페이지",
            "where": "새 대화", "chat_url": "", "item_key": "T72",
            "title": "T72 보내기", "message": "두 번 가면 안 되는 일", "mode": "send",
        }, now=100.0)
        mgr._pump_assign_queue(now=103.0, idle_seconds=20.0)
        mgr._pump_assign_queue(now=110.0, idle_seconds=20.0)
        mgr._pump_assign_queue(now=150.0, idle_seconds=20.0)

        # 단 한 번만 시도하고 다시 보내지 않는다
        assert len(attempts) == 1
        assert mgr._assign_queue == []
        assert mgr._last_assign_failure_reason == "보냈는지 확인 못 함"
        active = fw.active(150.0)
        assert any(it["feature"] == "맡기기" for it in active)
        # 글을 잃지 않고 todo_items 에 보존한다
        todos = list(mgr.cfg["todo_items"].values())
        assert len(todos) == 1
        assert todos[0]["state"] == "todo"
        assert todos[0]["text"] == "두 번 가면 안 되는 일"
    finally:
        _cleanup(mgr)


def test_waits_for_reply_queue(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    mgr._state = {
        "groups": [{
            "name": "홈페이지",
            "cards": [{
                "key": "P2", "name": "182", "open": True, "hwnd": 102,
                "kind": "ask", "chat_url": "https://claude.ai/chat/t69-home",
            }],
        }],
        "todo": [],
    }
    mgr.replies = {102: {"chat": {"messages": [{"who": "Claude", "text": "진행할까요?"}]}}}
    order = []
    mgr.reply_from_dashboard = lambda h, t, u, **kw: (order.append(("reply", h, u)), True)[-1]
    mgr.run_assign = lambda h, g, k, t, msg, send, **kw: (
        order.append(("assign", h)),
        setattr(mgr, "_last_assign_ok", True),
        setattr(mgr, "_last_assign_error", ""),
    )
    try:
        assert mgr._enqueue_answer({
            "url": "https://claude.ai/chat/t69-home", "hwnd": 102,
            "key": "P2", "name": "182", "reply_text": "진행할까요?",
        }, "응 진행해", now=100.0)
        mgr.assign_line_send({
            "who": "167", "who_key": "P1", "group": "홈페이지",
            "where": "새 대화", "chat_url": "", "item_key": "",
            "title": "새 일", "message": "새 일", "mode": "send",
        }, now=101.0)

        # 답 보내기 줄이 기다리고 있으면 일 맡기기는 먼저 움직이지 않는다
        mgr._pump_assign_queue(now=105.0, idle_seconds=20.0)
        assert order == []

        # 답 보내기가 먼저 끝난 뒤 일 맡기기가 실행된다
        mgr._pump_send_queue(now=106.0, idle_seconds=5.0)
        assert order == [("reply", 102, "https://claude.ai/chat/t69-home")]
        mgr._pump_assign_queue(now=107.0, idle_seconds=20.0)
        assert order == [("reply", 102, "https://claude.ai/chat/t69-home"), ("assign", 101)]
    finally:
        _cleanup(mgr)


def test_same_task_number_in_two_groups_is_guess():
    ctx = {
        "accounts": [
            {"key": "h1", "name": "167", "group": "홈페이지", "topics": [], "titles": [], "idle_since": 100, "state": "idle", "open": True},
            {"key": "m1", "name": "182", "group": "my-skills", "topics": [], "titles": [], "idle_since": 200, "state": "idle", "open": True},
        ],
        "groups": ["홈페이지", "my-skills"],
        "chats": [
            {"key": "h1", "group": "홈페이지", "title": "[T69] 알림장 수정", "url": "https://claude.ai/chat/home-t69"},
            {"key": "m1", "group": "my-skills", "title": "[T69] 스킬 점검", "url": "https://claude.ai/chat/ms-t69"},
        ],
        "last_group": "my-skills",
        "now": 1000,
    }
    got = al.plan("T69 마저 해", ctx)
    assert got["group"] == "my-skills"
    assert got["who_key"] == "m1"
    assert got["chat_url"] == "https://claude.ai/chat/ms-t69"
    assert got["guess"] is True
    assert "T69 가 여러 그룹에 있음 · 짐작" in got["why"]

    # 그룹을 적으면 짐작이 아니다
    explicit = al.plan("홈페이지 T69 마저 해", ctx)
    assert explicit["group"] == "홈페이지"
    assert explicit["who_key"] == "h1"
    assert explicit["chat_url"] == "https://claude.ai/chat/home-t69"
    assert explicit["guess"] is False
    assert "짐작" not in explicit["why"]


def test_sends_by_key_not_name(qapp, tmp_path, monkeypatch):
    # 이름이 똑같은 계정이 둘 있어도 who_key 로만 고르고 보낸다
    mgr = _make_manager(
        tmp_path, monkeypatch,
        windows={
            101: {"key": "P1", "folder": "P1", "chat_url": ""},
            102: {"key": "P2", "folder": "P2", "chat_url": ""},
        },
        groups={"홈페이지": ["P1", "P2"]},
        profiles={"P1": "민수 (a@example.com)", "P2": "민수 (b@example.com)"},
        worker_names={"sid:P1": "민수", "sid:P2": "민수"},
    )
    ctx = mgr.assign_context()
    planned = al.plan("알림장 수정", ctx)
    assert planned["who"] == "민수"
    assert planned["who_key"] in ("P1", "P2")
    assert planned["others_keys"] == [k for k in ("P1", "P2") if k != planned["who_key"]]

    # 두 번째 계정 키(P2)를 지정하면 101 이 아니라 102 로 보낸다
    sent_hwnds = []
    mgr.run_assign = lambda h, g, k, t, msg, send, **kw: (
        sent_hwnds.append(h),
        setattr(mgr, "_last_assign_ok", True),
        setattr(mgr, "_last_assign_error", ""),
    )
    try:
        # who 는 '민수'(겹치는 이름), who_key 는 P2
        mgr.assign_line_send({
            "who": "민수", "who_key": "P2", "group": "홈페이지",
            "where": "새 대화", "chat_url": "", "item_key": "",
            "title": "알림장 수정", "message": "알림장 수정", "mode": "send",
        }, now=100.0)
        mgr._pump_assign_queue(now=103.0, idle_seconds=20.0)
        assert sent_hwnds == [102]

        # 빈 who_key 는 맨 위 계정을 고르지 않고 거절한다
        bad = mgr.assign_line_send({
            "who": "민수", "who_key": "", "group": "홈페이지",
            "where": "새 대화", "chat_url": "", "item_key": "",
            "title": "빈 키", "message": "빈 키", "mode": "send",
        }, now=110.0)
        assert bad["ok"] is False and bad["status"] == "no_account"
    finally:
        _cleanup(mgr)


def test_assign_context_memory_only_and_criteria(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(
        tmp_path, monkeypatch,
        windows={
            101: {"key": "P1", "folder": "P1", "chat_url": "https://claude.ai/chat/c1"},
            102: {"key": "P2", "folder": "P2", "chat_url": ""},
            103: {"key": "P3", "folder": "P3", "chat_url": ""},
        },
        groups={"홈페이지": ["P1", "P2"], "my-skills": ["P3"]},
        worker_roles={
            "sid:P1": {"role": "만들기", "tag": "🌐", "topics": ["알림장"]},
            "sid:P2": {"role": "고치기", "tag": "🛠", "topics": ["급식"]},
        },
        replies={
            101: {"status": "끝남"},
            102: {"status": "답하는 중"},
        },
        pauses={"sid:P3": {"resume": (datetime.now() + timedelta(minutes=30)).isoformat()}},
    )
    mgr._window_title_cache = {101: "T69 알림장 수정 - Claude"}
    monkeypatch.setattr(wb, "task_tab_rows", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("task_tab_rows 금지")))
    monkeypatch.setattr(cp, "win_title", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("win_title 호출 금지")))
    try:
        ctx = mgr.assign_context()
        by_key = {a["key"]: a for a in ctx["accounts"]}
        assert by_key["P1"]["state"] == "idle" and by_key["P1"]["topics"] == ["알림장"]
        assert by_key["P2"]["state"] == "run"
        assert by_key["P3"]["state"] == "paused" and by_key["P3"]["free_at"] is not None
        assert any(c["url"] == "https://claude.ai/chat/c1" and "T69" in c["title"] for c in ctx["chats"])
    finally:
        _cleanup(mgr)


def test_continue_chat_uses_send_queue_and_confirms_185(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    sent = []
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text, kw.get("cooldown"))))
    mgr.reply_from_dashboard = lambda h, t, u, **kw: (sent.append((h, u, t)), True)[-1]
    try:
        res = mgr.assign_line_send({
            "who": "182", "who_key": "P2", "group": "홈페이지",
            "where": "하던 대화", "chat_url": "https://claude.ai/chat/t69-home",
            "item_key": "T69", "title": "T69 마저", "message": "T69 마저 해", "mode": "send",
        }, now=100.0)
        assert res["ok"] is True and res["status"] == "queued_reply"
        assert mgr.send_queue.waiting_urls() == ["https://claude.ai/chat/t69-home"]

        mgr._pump_send_queue(now=104.0, idle_seconds=20.0)
        assert len(sent) == 1
        assert sent[0][0] == 102 and sent[0][1] == "https://claude.ai/chat/t69-home"
        assert il.CLOSING_RULE in sent[0][2]
        assert signals == [(185, "한 줄로 맡김: 182 · 누른 뒤 4초", 0)]
    finally:
        _cleanup(mgr)


def _plan(**kw):
    return {"who": "claude-web-182", "who_key": "P2", "group": "홈페이지", "where": "새 대화", "chat_url": "", "item_key": "",
            "title": "글꼴", "message": "글꼴 키워 줘", "mode": "send", **kw}


def test_prepare_moves_to_chat_and_keeps_busy_window(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    del mgr._prepare_assign_window
    moved = []
    monkeypatch.setattr(cp, "is_streaming", lambda h: False)
    monkeypatch.setattr(cp, "page_url", lambda h: "https://claude.ai/chat/other")
    monkeypatch.setattr(cp, "run_in_claude_tab", lambda h, fn, need=(): fn())
    mgr.open_chat_in_tab = lambda h, u: (moved.append(u) or True, "")
    try:
        assert mgr._prepare_assign_window(102, "https://claude.ai/chat/t69-home") == ""
        assert moved == ["https://claude.ai/chat/t69-home"]
        mgr.open_chat_in_tab = lambda h, u: (False, "그 대화로 가지 못함")
        assert "글은 안 넣음" in mgr._prepare_assign_window(102, "https://claude.ai/chat/t69-home")
        monkeypatch.setattr(cp, "is_streaming", lambda h: True)
        moved.clear()
        assert mgr._prepare_assign_window(102, "https://claude.ai/chat/t69-home") == "답하는 중" and moved == []
    finally:
        _cleanup(mgr)


def test_busy_window_waits_then_returns_to_todo(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    mgr._prepare_assign_window = lambda h, u="": "답하는 중"
    mgr.run_assign = lambda *a, **kw: (_ for _ in ()).throw(AssertionError("일하는 창에 넣으면 안 됨"))
    try:
        assert mgr.assign_line_send(_plan(), now=100.0)["ok"]
        mgr._pump_assign_queue(now=110.0, idle_seconds=20.0)
        assert mgr._assign_queue[0]["ready_at"] == 140.0 and not mgr.cfg["todo_items"]
        mgr._pump_assign_queue(now=100.0 + 20 * 60, idle_seconds=20.0)
        assert mgr._assign_queue == []
        assert [v["text"] for v in mgr.cfg["todo_items"].values()] == ["글꼴 키워 줘"]
        assert mgr._last_assign_failure_reason == "답하는 중"
    finally:
        _cleanup(mgr)


def test_quit_returns_unsent_jobs_to_todo(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr.assign_line_send(_plan(), now=100.0)["ok"]
        assert mgr.assign_line_send(_plan(where="하던 대화", chat_url="https://claude.ai/chat/t69-home", message="T69 마저"), now=101.0)["ok"]
        mgr._flush_assign_to_todo()
        assert sorted(v["text"] for v in mgr.cfg["todo_items"].values()) == ["T69 마저", "글꼴 키워 줘"]
        assert mgr.send_queue.waiting_urls() == [] and mgr._assign_queue == []
        mgr._flush_assign_to_todo()   # 다시 불러도 늘지 않음
        assert len(mgr.cfg["todo_items"]) == 2
    finally:
        _cleanup(mgr)


def test_failure_name_matches_success_log(qapp, tmp_path, monkeypatch):
    import time
    mgr = _make_manager(tmp_path, monkeypatch, worker_names={"sid:P2": "claude-web-182"})
    try:
        now = time.time()
        mgr._note_assign_failure(mgr._failure_name("P2", "claude-web-182"), "창이 닫힘")
        assert [x["names"] for x in fw.active(now)] == [["182"]]
        fw.note("맡기기", ["성공 182 (b@example.com) — T1"], now + 1)
        assert fw.active(now + 1) == []
    finally:
        _cleanup(mgr)


def test_long_job_keeps_full_text_in_todo(qapp, tmp_path, monkeypatch):
    from side_bar import assign_todo_rows
    mgr = _make_manager(tmp_path, monkeypatch)
    long = "첫 줄\n" + "가" * 500 + "\n끝 줄"
    try:
        assert mgr.assign_line_send(_plan(message=long), now=100.0)["ok"]
        mgr._flush_assign_to_todo()
        item = next(iter(mgr.cfg["todo_items"].values()))
        assert item["full"] == long and len(item["text"]) == 300
        assert assign_todo_rows(todo_items=mgr.cfg["todo_items"])[0]["prefill"] == "홈페이지 " + long
    finally:
        _cleanup(mgr)
