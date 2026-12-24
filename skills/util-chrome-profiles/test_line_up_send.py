"""다음 일 줄 세우기 매니저 시험 (ISSUE-186, 조각 2).

실제 창·진짜 설정·실제 예약 작업을 건드리지 않고 대역(fake)과 tmp_path 로만 검증한다.
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime, timedelta

import pytest

import answer_card as ac
import assign_line as al
import chrome_profiles as cp
import failure_watch as fw
import item_links as il
import line_up as lu
import side_bar as sb
import work_board as wb

CHAT_URL = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
DONE_TEXT = "요청하신 수정을 모두 마쳤습니다."
ASK_TEXT = "이대로 진행할까요?"


def _reply(text=DONE_TEXT, status="끝남", sig=None, who="Claude", streaming=False):
    chat = {"messages": [{"who": who, "text": text}] if text else [], "streaming": streaming}
    entry = {"chat": chat, "status": status, "last_text": text, "sleeping": False}
    if sig is not None:
        entry["sig"] = sig
    return entry


def _make_manager(tmp_path, monkeypatch, *, windows=None, groups=None, profiles=None,
                  worker_names=None, worker_roles=None, pauses=None, replies=None,
                  writer_role=True, todo_items=None):
    fw.reset()
    monkeypatch.setattr(cp, "data_dir", lambda _skill: tmp_path)
    monkeypatch.setattr(cp, "automation_log", lambda *a, **kw: None)
    monkeypatch.setattr(cp, "activate", lambda hwnd: True)
    mgr = cp.Manager.__new__(cp.Manager)
    cp.QMainWindow.__init__(mgr)
    mgr.writer_role = writer_role
    mgr.cfg = {
        "todo_items": dict(todo_items or {}),
        "worker_names": dict(worker_names or {}),
        "worker_roles": dict(worker_roles or {}),
        "chat_history": {},
        "closed_states": {},
        "group_prompts": {},
    }
    mgr.profiles = dict(profiles or {
        "P1": "167 (a@example.com)",
        "P2": "182 (b@example.com)",
    })
    mgr.windows = dict(windows if windows is not None else {
        101: {"key": "P1", "folder": "P1", "chat_url": ""},
        102: {"key": "P2", "folder": "P2", "chat_url": CHAT_URL},
    })
    mgr._window_title_cache = {}
    mgr.replies = dict(replies if replies is not None else {102: _reply(DONE_TEXT, sig="sig-1")})
    mgr.repo_status = {}
    mgr.recent_chats = {}
    mgr.work_chats_records = {}
    mgr.chat_items = {}
    mgr.pauses = dict(pauses or {})
    mgr.pending_assign = {}
    mgr.side_bar = None
    mgr.save_calls = 0

    def _save():
        mgr.save_calls += 1

    mgr.save = _save
    mgr.dashboard_note = lambda *a, **kw: None
    mgr.notify = lambda *a, **kw: None
    mgr.sid = lambda key: f"sid:{key}"
    group_map = dict(groups or {"홈페이지": ["P1", "P2"]})
    mgr.group_names = lambda: list(group_map)
    mgr.group_profile_keys = lambda g: list(group_map.get(g, ()))
    mgr.is_memo = lambda key: False
    mgr.is_claude_excluded = lambda key: False
    mgr._state = {"groups": [], "todo": []}
    mgr.recent_dashboard_state = lambda: mgr._state
    mgr.dashboard_state = lambda: mgr._state
    mgr._init_answer_flow(now=100.0)
    mgr._prepare_assign_window = lambda hwnd, url="": ""
    pump = mgr._pump_line_up

    def fresh_pump(*, now, idle_seconds, reread=True):
        """실제로는 창 읽기가 'seen' 을 남긴다. reread=False 면 그 사이 창을 다시 읽지 못한 것."""
        for reply in mgr.replies.values():
            if reread or "seen" not in reply:
                reply["seen"] = now
        pump(now=now, idle_seconds=idle_seconds)
    mgr._pump_line_up = fresh_pump
    return mgr


def _cleanup(mgr):
    for attr in ("send_queue_timer", "_assign_timer", "_line_up_timer"):
        t = getattr(mgr, attr, None)
        if t is not None:
            t.stop()
    if getattr(mgr, "answer_card", None) is not None:
        mgr.answer_card.close()
    fw.reset()


def test_busy_account_goes_to_line(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(
        tmp_path, monkeypatch,
        windows={
            101: {"key": "P1", "folder": "P1", "chat_url": ""},
            102: {"key": "P2", "folder": "P2", "chat_url": CHAT_URL},
        },
        replies={102: _reply("작업 중", status="답하는 중", streaming=True)},
    )
    mgr._window_title_cache = {102: "T69 알림장 수정 - Claude"}
    try:
        # 미리 1건 넣어 두어 다음 차례가 2번째가 되게 한다
        first = mgr.assign_line_send({
            "who": "182", "who_key": "P2", "group": "홈페이지",
            "where": "새 대화", "chat_url": "", "item_key": "",
            "title": "첫 일", "message": "첫 일", "mode": "line_up",
        }, now=100.0)
        assert first["ok"] is True and first["no"] == 1
        assert mgr.save_calls == 1
        assert mgr._line_up_timer.isActive() is True

        ctx = mgr.assign_context()
        # 새 대화 (일하는 계정 직접 지정)
        p_new = al.plan("182 둘째 일", ctx)
        assert p_new["mode"] == "line_up"
        assert p_new["queue_no"] == 2
        assert "일하는 중" in p_new["why"]

        # 하던 대화 (T69 가 일하는 계정 대화)
        p_cont = al.plan("T69 이어서 고쳐 줘", ctx)
        assert p_cont["where"] == "하던 대화"
        assert p_cont["mode"] == "line_up"
        assert p_cont["queue_no"] == 2
        assert "일하는 중" in p_cont["why"]

        # 같이·나중에 는 그대로
        assert al.plan("같이 182 둘째 일", ctx)["mode"] == "together"
        assert al.plan("나중에 둘째 일", ctx)["mode"] == "later"

        # 카드 '어디에' 에 '182 다음 차례로 (2번째)'
        card = mgr._ensure_answer_card()
        card.show_assign("182 둘째 일", context=ctx)
        assert "182 다음 차례로 (2번째)" in card.assign_where_label.text()

        # 엔터 두 번 → line_up.add + save()
        card._handle_assign_enter()
        assert card._assign_confirmed is True
        card._handle_assign_enter()
        assert mgr.save_calls == 2
        assert len(lu.rows(mgr.cfg["todo_items"], "sid:P2")) == 2

        # 3번째 넣고 4번째는 거절 → 카드에 까닭 보이고 글을 지우지 않는다
        assert mgr.assign_line_send({
            "who": "182", "who_key": "P2", "group": "홈페이지",
            "where": "새 대화", "chat_url": "", "item_key": "",
            "title": "셋째 일", "message": "셋째 일", "mode": "line_up",
        }, now=101.0)["ok"] is True

        ctx2 = mgr.assign_context()
        card.show_assign("182 넷째 일", context=ctx2)
        card._handle_assign_enter()
        card._handle_assign_enter()
        assert "3개" in card.assign_help_label.text()
        assert card.assign_input.text() == "182 넷째 일"
        assert len(lu.rows(mgr.cfg["todo_items"], "sid:P2")) == 3
        assert mgr.save_calls == 3

        # 빈 키는 맨 위 계정을 고르지 않고 거절
        bad = mgr.assign_line_send({
            "who": "182", "who_key": "", "group": "홈페이지",
            "where": "새 대화", "chat_url": "", "item_key": "",
            "title": "빈 키", "message": "빈 키", "mode": "line_up",
        }, now=102.0)
        assert bad["ok"] is False and bad["status"] == "no_account"
    finally:
        _cleanup(mgr)


def test_sends_after_two_reads(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    sent = []
    signals = []
    monkeypatch.setattr(cp, "read_messages", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("창을 새로 읽으면 안 됨")))
    monkeypatch.setattr(cp, "win_title", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("win_title 금지")))
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text, kw.get("cooldown"))))
    mgr.reply_from_dashboard = lambda h, text, url, **kw: (sent.append((h, url, text)), True)[-1]
    try:
        r1 = lu.add(mgr.cfg["todo_items"], "sid:P2", "첫 번째 다음 일", "홈페이지")
        lu.add(mgr.cfg["todo_items"], "sid:P2", "두 번째 다음 일", "홈페이지")
        mgr._line_up_timer.start()

        # 첫 번째 읽기 (t=100) — 보내지 않음
        mgr._pump_line_up(now=100.0, idle_seconds=20.0)
        assert sent == []
        # 20초 안 (t=120.0) — 보내지 않음
        mgr._pump_line_up(now=120.0, idle_seconds=20.0)
        assert sent == []
        # 20초 넘음 (t=121.0) — 보냄
        mgr._pump_line_up(now=121.0, idle_seconds=20.0)
        assert len(sent) == 1
        assert sent[0][0] == 102 and sent[0][1] == CHAT_URL
        assert sent[0][2].startswith("첫 번째 다음 일")
        assert il.CLOSING_RULE in sent[0][2]
        assert wb.STATUS_HINT in sent[0][2]

        it1 = mgr.cfg["todo_items"][r1["tid"]]
        assert it1["state"] == "doing"
        assert "queue_wait" not in it1 and "queue_sid" not in it1 and "queue_no" not in it1
        assert it1.get("chats") and it1["chats"][-1]["url"] == CHAT_URL
        assert signals == [(186, "다음 차례 보냄: 182 · 남은 1", 0)]
        assert mgr.save_calls == 2   # begin 전 1번 + confirm 후 1번

        # 같은 답 sig 에는 두 번째 일을 연달아 보내지 않는다
        mgr._pump_line_up(now=150.0, idle_seconds=20.0)
        mgr._pump_line_up(now=180.0, idle_seconds=20.0)
        assert len(sent) == 1
    finally:
        _cleanup(mgr)


def test_question_waits(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch, replies={102: _reply(ASK_TEXT, status="끝남", sig="sig-q")})
    sent = []
    mgr.reply_from_dashboard = lambda h, text, url, **kw: (sent.append((h, url, text)), True)[-1]
    try:
        lu.add(mgr.cfg["todo_items"], "sid:P2", "다음 일", "홈페이지")
        # 질문 문장
        mgr._pump_line_up(now=100.0, idle_seconds=20.0)
        mgr._pump_line_up(now=150.0, idle_seconds=20.0)
        assert sent == []

        # 상태가 '내 답 필요'
        mgr.replies[102] = _reply(DONE_TEXT, status="내 답 필요", sig="sig-ask-status")
        mgr._pump_line_up(now=200.0, idle_seconds=20.0)
        mgr._pump_line_up(now=250.0, idle_seconds=20.0)
        assert sent == []

        # 마지막 글이 사용자 글(Claude 답 전)
        mgr.replies[102] = _reply("잠시만", status="끝남", sig="sig-user", who="User")
        mgr._pump_line_up(now=300.0, idle_seconds=20.0)
        mgr._pump_line_up(now=350.0, idle_seconds=20.0)
        assert sent == []

        # 빈 답
        mgr.replies[102] = _reply("", status="끝남", sig="sig-empty")
        mgr._pump_line_up(now=400.0, idle_seconds=20.0)
        mgr._pump_line_up(now=450.0, idle_seconds=20.0)
        assert sent == []
    finally:
        _cleanup(mgr)


def test_not_writer_never_sends(qapp, tmp_path, monkeypatch):
    todos = {}
    added = lu.add(todos, "sid:P2", "저장 담당 아닐 때 일", "홈페이지")
    lu.begin(todos, added["tid"], "sig-old")
    lu.add(todos, "sid:P2", "두 번째 일", "홈페이지")
    mgr = _make_manager(tmp_path, monkeypatch, writer_role=False, todo_items=todos)
    sent = []
    mgr.reply_from_dashboard = lambda h, text, url, **kw: (sent.append((h, url, text)), True)[-1]
    try:
        # 켤 때 unsure 도 건드리지 않는다
        assert mgr.cfg["todo_items"][added["tid"]].get("queue_wait") is True
        assert fw.active(100.0) == []

        mgr._pump_line_up(now=100.0, idle_seconds=20.0)
        mgr._pump_line_up(now=150.0, idle_seconds=20.0)
        assert sent == []
        assert mgr.save_calls == 0
        assert mgr.cfg["todo_items"][added["tid"]].get("queue_wait") is True
        assert fw.active(150.0) == []
    finally:
        _cleanup(mgr)


def test_paused_or_closed_waits(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    sent = []
    mgr.reply_from_dashboard = lambda h, text, url, **kw: (sent.append((h, url, text)), True)[-1]
    try:
        lu.add(mgr.cfg["todo_items"], "sid:P2", "잠깐 기다릴 일", "홈페이지")
        # 첫 읽기를 해 두고
        mgr._pump_line_up(now=100.0, idle_seconds=20.0)

        # 멈춤(soft pause) 중에는 보내지 않고 이전 읽기를 지운다
        mgr.pauses = {"sid:P2": {"resume": datetime.fromtimestamp(500.0).isoformat()}}
        mgr._pump_line_up(now=130.0, idle_seconds=20.0)
        assert sent == []

        # 멈춤이 풀려도 두 번 새로 읽어야 한다
        mgr.pauses = {}
        mgr._pump_line_up(now=140.0, idle_seconds=20.0)
        assert sent == []

        # 창이 닫힘 → 기다리고 이전 읽기를 지운다
        saved_win = mgr.windows.pop(102)
        mgr._pump_line_up(now=170.0, idle_seconds=20.0)
        assert sent == []

        # 창이 다시 열림(주소 없음) → 기다림
        mgr.windows[102] = {"key": "P2", "folder": "P2", "chat_url": ""}
        mgr._pump_line_up(now=180.0, idle_seconds=20.0)
        mgr._pump_line_up(now=210.0, idle_seconds=20.0)
        assert sent == []

        # 주소가 돌아오면 두 번 읽은 뒤 보냄
        mgr.windows[102] = saved_win
        mgr._pump_line_up(now=220.0, idle_seconds=20.0)
        assert sent == []
        mgr._pump_line_up(now=241.0, idle_seconds=20.0)
        assert len(sent) == 1
    finally:
        _cleanup(mgr)


def test_saved_doing_before_send(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    seen = {}
    events = []
    orig_save = mgr.save

    def track_save():
        events.append("save")
        orig_save()

    mgr.save = track_save
    added = lu.add(mgr.cfg["todo_items"], "sid:P2", "먼저 저장할 일", "홈페이지")

    def fake_reply(h, text, url, **kw):
        events.append("send")
        item = mgr.cfg["todo_items"][added["tid"]]
        seen["state"] = item["state"]
        seen["queue_wait"] = item.get("queue_wait")
        seen["queue_sent_sig"] = item.get("queue_sent_sig")
        seen["saves_before_send"] = events.count("save")
        return True

    mgr.reply_from_dashboard = fake_reply
    try:
        mgr._pump_line_up(now=100.0, idle_seconds=20.0)
        mgr._pump_line_up(now=125.0, idle_seconds=20.0)
        assert events == ["save", "send", "save"]
        assert seen == {
            "state": "doing",
            "queue_wait": True,
            "queue_sent_sig": "sig-1",
            "saves_before_send": 1,
        }
    finally:
        _cleanup(mgr)


def test_unknown_result_not_resent(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch, worker_names={"sid:P2": "claude-web-182"})
    attempts = []

    def unknown_reply(h, text, url, **kw):
        attempts.append((h, url, text))
        mgr._last_reply_error = "입력칸에 못 넣음"
        return False

    mgr.reply_from_dashboard = unknown_reply
    try:
        added = lu.add(mgr.cfg["todo_items"], "sid:P2", "두 번 가면 안 되는 일", "홈페이지")
        mgr._pump_line_up(now=100.0, idle_seconds=20.0)
        mgr._pump_line_up(now=125.0, idle_seconds=20.0)
        # 이후 여러 번 돌아도 다시 보내지 않는다
        mgr._pump_line_up(now=150.0, idle_seconds=20.0)
        mgr._pump_line_up(now=200.0, idle_seconds=20.0)

        assert len(attempts) == 1
        item = mgr.cfg["todo_items"][added["tid"]]
        assert item["state"] == "doing"
        assert "queue_wait" not in item and "queue_sid" not in item
        assert mgr._last_assign_failure_reason == cp.Manager.ASSIGN_UNKNOWN_REASON
        active = fw.active()
        assert any(x["feature"] == "맡기기" and x["names"] == ["182"] for x in active)
    finally:
        _cleanup(mgr)


@pytest.mark.parametrize("second", ["창을 앞으로 가져오지 못함", cp.INTERRUPTED])   # 둘 다 글을 넣기 전에 멈춘 것(ISSUE-207)
def test_two_failures_show_red_line(qapp, tmp_path, monkeypatch, second):
    mgr = _make_manager(tmp_path, monkeypatch, worker_names={"sid:P2": "claude-web-182"})
    errors = ["답하는 중", second]
    calls = []

    def fail_before_typing(h, text, url, **kw):
        err = errors.pop(0)
        calls.append(err)
        mgr._last_reply_error = err
        return False

    mgr.reply_from_dashboard = fail_before_typing
    try:
        long_text = "아주 긴 지시 원문 " * 40 + "끝"
        added = lu.add(mgr.cfg["todo_items"], "sid:P2", long_text, "홈페이지")

        # 1차 실패 ('답하는 중') → 다시 차례 맨 앞으로, 아직 붉은 줄 없음
        mgr._pump_line_up(now=100.0, idle_seconds=20.0)
        mgr._pump_line_up(now=125.0, idle_seconds=20.0)
        assert calls == ["답하는 중"]
        assert mgr.cfg["todo_items"][added["tid"]]["state"] == "todo"
        assert mgr.cfg["todo_items"][added["tid"]]["queue_sid"] == "sid:P2"
        assert fw.active() == []

        # 2차 실패 ('앞으로 가져오지 못함') → 멈추고 붉은 줄 표시, 원문 보존
        mgr._pump_line_up(now=130.0, idle_seconds=20.0)
        mgr._pump_line_up(now=155.0, idle_seconds=20.0)
        assert calls == ["답하는 중", second]
        it = mgr.cfg["todo_items"][added["tid"]]
        assert it["state"] == "todo"
        assert "queue_sid" not in it and "queue_no" not in it
        assert it["full"] == long_text
        active = fw.active()
        assert [x["names"] for x in active] == [["182"]]

        # 같은 이름으로 성공 로그가 남으면 붉은 줄이 지워진다
        fw.note("맡기기", ["성공 182 (b@example.com) — 다음 일"])
        assert fw.active() == []
    finally:
        _cleanup(mgr)


def test_restart_does_not_resend(qapp, tmp_path, monkeypatch):
    todos = {}
    r1 = lu.add(todos, "sid:P2", "꺼지기 전 보내던 일", "홈페이지")
    lu.add(todos, "sid:P2", "다음 기다리던 일", "홈페이지")
    lu.begin(todos, r1["tid"], "sig-1")

    mgr = _make_manager(tmp_path, monkeypatch, writer_role=True, todo_items=todos)
    sent = []
    mgr.reply_from_dashboard = lambda h, text, url, **kw: (sent.append((h, url, text)), True)[-1]
    try:
        # 켤 때 unsure 로 확인 → doing 그대로, 실패 줄 기록, 다시 안 보냄
        it1 = mgr.cfg["todo_items"][r1["tid"]]
        assert it1["state"] == "doing"
        assert "queue_wait" not in it1 and "queue_sid" not in it1
        assert mgr._last_assign_failure_reason == cp.Manager.ASSIGN_UNKNOWN_REASON
        assert any(x["feature"] == "맡기기" and x["names"] == ["182"] for x in fw.active())

        # 같은 답 sig-1 에는 r1 도 r2 도 보내지 않는다
        mgr._pump_line_up(now=100.0, idle_seconds=20.0)
        mgr._pump_line_up(now=130.0, idle_seconds=20.0)
        assert sent == []
    finally:
        _cleanup(mgr)


def test_waits_for_reply_queue(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    sent = []
    mgr.reply_from_dashboard = lambda h, text, url, **kw: (sent.append((h, url, text)), True)[-1]
    try:
        lu.add(mgr.cfg["todo_items"], "sid:P2", "차례 일", "홈페이지")
        # 답 보내기 줄에 P2 것이 기다리는 중 (ready_at 이 미래여도 대기)
        assert mgr.send_queue.add(CHAT_URL, 102, "P2", "182", "답장 먼저", 100.0)
        mgr.send_queue._items[0].ready_at = 999.0

        mgr._pump_line_up(now=100.0, idle_seconds=20.0)
        mgr._pump_line_up(now=125.0, idle_seconds=20.0)
        assert sent == []

        # 답 보내기 줄 비웠지만 맡기기 줄에 P2 것이 있음
        mgr.send_queue._items.clear()
        mgr._assign_queue.append({"who_key": "P2", "raw_message": "맡기기 먼저"})
        mgr._pump_line_up(now=126.0, idle_seconds=20.0)
        assert sent == []

        # 맡기기 줄도 비웠지만 손 뗀 지 20초 안 됨(ISSUE-202)
        mgr._assign_queue.clear()
        mgr._pump_line_up(now=127.0, idle_seconds=19.9)
        assert sent == []

        # 다른 보내기 중
        mgr._reply_sending = True
        mgr._pump_line_up(now=128.0, idle_seconds=20.0)
        assert sent == []
        mgr._reply_sending = False

        # 카드 쓰는 중
        class _FakeCard:
            def is_composing(self):
                return True

        mgr.answer_card = _FakeCard()
        mgr._pump_line_up(now=129.0, idle_seconds=20.0)
        assert sent == []
        mgr.answer_card = None

        # 모두 비면 그제야 보냄
        mgr._pump_line_up(now=130.0, idle_seconds=20.0)
        assert len(sent) == 1
    finally:
        _cleanup(mgr)


def test_queued_item_not_in_todo_rows(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        wb.add_todo(mgr.cfg["todo_items"], "그냥 적어 둔 일", "홈페이지")
        q = lu.add(mgr.cfg["todo_items"], "sid:P2", "차례에 선 일", "홈페이지")

        rows = sb.assign_todo_rows(todo_items=mgr.cfg["todo_items"])
        assert [r["prefill"] for r in rows] == ["홈페이지 그냥 적어 둔 일"]

        # 매니저가 꺼질 때 _flush_assign_to_todo 도 차례에 선 일을 건드리거나 늘리지 않는다
        mgr._assign_queue.append({
            "who_key": "P2", "group": "홈페이지",
            "raw_message": "차례에 선 일", "todo_id": q["tid"],
        })
        mgr._flush_assign_to_todo()
        assert len(mgr.cfg["todo_items"]) == 2
        assert mgr.cfg["todo_items"][q["tid"]]["queue_sid"] == "sid:P2"
        assert mgr.cfg["todo_items"][q["tid"]]["queue_no"] == 1
    finally:
        _cleanup(mgr)


def test_same_old_reading_is_not_two_reads(qapp, tmp_path, monkeypatch):
    """창이 가려져 다시 못 읽으면 '끝남'이 옛 값일 수 있다 — 그 사이 물음이 떴을지 모르니 안 보낸다."""
    mgr = _make_manager(tmp_path, monkeypatch, replies={102: _reply(sig="sig-1")},
                        windows={102: {"key": "P2", "folder": "P2", "chat_url": CHAT_URL}})
    sent = []
    mgr.reply_from_dashboard = lambda *a, **k: sent.append(a) or True
    try:
        assert lu.add(mgr.cfg["todo_items"], "sid:P2", "둘째 일", "홈페이지")["ok"]
        mgr._pump_line_up(now=100.0, idle_seconds=20.0)
        mgr._pump_line_up(now=130.0, idle_seconds=5.0, reread=False)
        mgr._pump_line_up(now=300.0, idle_seconds=5.0, reread=False)
        assert sent == []
        mgr._pump_line_up(now=310.0, idle_seconds=20.0)
        assert len(sent) == 1
    finally:
        _cleanup(mgr)
