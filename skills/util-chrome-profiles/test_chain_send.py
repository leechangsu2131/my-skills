"""다음 계정 잇기 매니저 흐름 시험 (ISSUE-198)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import queue

import assign_line as al
import chain
import chrome_profiles as cp
import failure_watch as fw

CHAT_167 = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
DONE_TEXT = "요청하신 수정을 모두 마쳤습니다. MR !127 올렸습니다."
NO_TODO_TEXT = "정리 완료.\n사용자가 결정하거나 해줄 일: 없음"
REST_TEXT = "여기에 결과를 적어 두었습니다."
ASK_TEXT = "이대로 진행할까요?"
CUT_TEXT = "작업을 이어 가는 중\n일시 중지됨: 사용량 제한이 초기화되는 시각: 오후 9:00 · 5분 전"


def _reply(text=DONE_TEXT, status="끝남", sig="sig-1", who="Claude", streaming=False, seen=100.0):
    chat = {"messages": [{"who": who, "text": text}] if text else [], "streaming": streaming}
    return {
        "chat": chat,
        "status": status,
        "last_text": text,
        "sleeping": False,
        "sig": sig,
        "seen": seen,
    }


def _make_manager(tmp_path, monkeypatch, *, windows=None, groups=None, profiles=None,
                  profile_info=None, worker_names=None, worker_roles=None, pauses=None,
                  replies=None, writer_role=True, todo_items=None, memos=None, excluded=None):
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
    mgr.profiles = dict(profiles if profiles is not None else {
        "P1": "167 (a@example.com)",
        "P2": "163 (b@example.com)",
        "P3": "164 (c@example.com)",
    })
    if profile_info is not None:
        mgr.profile_info = dict(profile_info)
    else:
        mgr.profile_info = {k: {"name": v} for k, v in mgr.profiles.items()}
    mgr.windows = dict(windows if windows is not None else {
        101: {"key": "P1", "folder": "P1", "chat_url": CHAT_167},
        102: {"key": "P2", "folder": "P2", "chat_url": ""},
        103: {"key": "P3", "folder": "P3", "chat_url": ""},
    })
    mgr._window_title_cache = {101: "T101 화면 정리 - Claude"}
    mgr.replies = dict(replies if replies is not None else {
        101: _reply(DONE_TEXT, sig="sig-1", seen=100.0),
    })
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
    mgr.notes = []
    mgr.dashboard_note = lambda hwnd, msg, **kw: mgr.notes.append((hwnd, msg))
    mgr.notify = lambda *a, **kw: None
    mgr.sid = lambda key: f"sid:{key}"
    group_map = dict(groups if groups is not None else {
        "홈페이지": ["P1", "P2"],
        "다른그룹": ["P3"],
    })
    mgr.group_names = lambda: list(group_map)
    mgr.group_profile_keys = lambda g: list(group_map.get(g, ()))
    mgr.group_of_key = lambda k: next((g for g, ks in group_map.items() if k in ks), None)
    memo_set = set(memos or ())
    excluded_set = set(excluded or ())
    mgr.is_memo = lambda key: key in memo_set
    mgr.is_claude_excluded = lambda key: key in excluded_set
    mgr._state = {"groups": [], "todo": []}
    mgr.recent_dashboard_state = lambda: mgr._state
    mgr.dashboard_state = lambda: mgr._state
    mgr._dashboard_at = 1.0
    mgr._init_answer_flow(now=100.0)
    mgr._prepare_assign_window = lambda hwnd, url="": ""
    return mgr


def _cleanup(mgr):
    for attr in ("send_queue_timer", "_assign_timer", "_line_up_timer", "_chain_timer", "_merge_timer", "_brief_timer"):
        t = getattr(mgr, attr, None)
        if t is not None:
            t.stop()
    if getattr(mgr, "answer_card", None) is not None:
        mgr.answer_card.close()
    fw.reset()


def test_registered_finished_reply_waits_for_next(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    sent = []
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text)))
    mgr.assign_line_send = lambda plan, **kw: (sent.append(plan), {"ok": True, "name": plan["who"]})[1]
    try:
        r = mgr.add_chain("P1", "163 검토해 줘", now=100.0)
        assert r["ok"] is True and mgr._chain_timer.isActive() is True

        # 이미 끝나 있던 sig-1 은 계속 봐도 안 이음
        mgr.replies[101]["seen"] = 100.0
        mgr._pump_chain(now=100.0)
        mgr.replies[101]["seen"] = 140.0
        mgr._pump_chain(now=140.0)
        assert sent == []

        # 새 답 sig-2 가 20초 넘게 두 번 보이면 이음
        mgr.replies[101] = _reply("두 번째 일. " + DONE_TEXT, sig="sig-2", seen=200.0)
        mgr._pump_chain(now=200.0)
        assert sent == []
        mgr.replies[101]["seen"] = 221.0
        mgr._pump_chain(now=221.0)
        assert len(sent) == 1
        assert sent[0]["who_key"] == "P2"
        assert "앞 일: 167 이 「T101 화면 정리」에서 끝냄 · MR !127" in sent[0]["message"]
        assert "앞 일의 끝 보고:" in sent[0]["message"]
        assert r["tid"] not in mgr.cfg["todo_items"]
        assert signals == [(198, "다음 계정으로 이음: 167 → 163")]
        assert mgr._chain_timer.isActive() is False
    finally:
        _cleanup(mgr)


def test_streaming_chain_fires_on_current_reply_finish(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(
        tmp_path, monkeypatch,
        replies={101: _reply("작업 중", status="답하는 중", sig="sig-run", streaming=True, seen=100.0)},
    )
    sent = []
    mgr.assign_line_send = lambda plan, **kw: (sent.append(plan), {"ok": True, "name": plan["who"]})[1]
    try:
        r = mgr.add_chain("P1", "163 이어서 봐 줘", now=100.0)
        assert r["ok"] is True
        assert mgr.cfg["todo_items"][r["tid"]]["after"]["sig"] == ""

        # 같은 sig 라도 답하는 중엔 빈 sig 로 등록됐으므로 이번 답이 끝나면 이음
        mgr.replies[101] = _reply(DONE_TEXT, status="끝남", sig="sig-run", seen=110.0)
        mgr._pump_chain(now=110.0)
        assert sent == []
        mgr.replies[101]["seen"] = 131.0
        mgr._pump_chain(now=131.0)
        assert len(sent) == 1
        assert sent[0]["who_key"] == "P2"
    finally:
        _cleanup(mgr)


def test_question_usage_cut_no_todo_and_rest_60s(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(
        tmp_path, monkeypatch,
        replies={101: _reply("시작", status="답하는 중", sig="s0", streaming=True, seen=100.0)},
    )
    sent = []
    mgr.assign_line_send = lambda plan, **kw: (sent.append(plan), {"ok": True, "name": plan["who"]})[1]
    try:
        mgr.add_chain("P1", "163 검토해 줘", now=100.0)

        # 질문으로 끝나면 안 이음
        mgr.replies[101] = _reply(ASK_TEXT, status="끝남", sig="s-ask", seen=110.0)
        mgr._pump_chain(now=110.0)
        mgr._pump_chain(now=200.0)  # stale
        mgr.replies[101]["seen"] = 160.0
        mgr._pump_chain(now=160.0)
        assert sent == []

        # 사용량으로 끊긴 답은 '' 이고 rested 도 False → 안 이음
        mgr.replies[101] = _reply(CUT_TEXT, status="끝남", sig="s-cut", seen=200.0)
        assert mgr._reply_line_up_state(mgr.replies[101])[0] == ""
        assert mgr._reply_rested(mgr.replies[101]) is False
        mgr._pump_chain(now=200.0)
        mgr.replies[101]["seen"] = 270.0
        mgr._pump_chain(now=270.0)
        assert sent == []

        # rest (status=='끝남', finished/asking/midway 아님) → 60초 넘어야 이음
        mgr.replies[101] = _reply(REST_TEXT, status="끝남", sig="s-rest", seen=300.0)
        assert mgr._reply_rested(mgr.replies[101]) is True
        mgr._pump_chain(now=300.0)
        mgr.replies[101]["seen"] = 359.0
        mgr._pump_chain(now=359.0)
        assert sent == []
        mgr.replies[101]["seen"] = 361.0
        mgr._pump_chain(now=361.0)
        assert len(sent) == 1

        # '해줄 일: 없음' 은 finished → 20초 넘으면 이음
        sent.clear()
        mgr.replies[101] = _reply("진행", status="답하는 중", sig="s-run2", streaming=True, seen=400.0)
        mgr.add_chain("P1", "163 마무리 확인", now=400.0)
        mgr.replies[101] = _reply(NO_TODO_TEXT, status="끝남", sig="s-notodo", seen=410.0)
        assert mgr._reply_line_up_state(mgr.replies[101])[0] == "finished"
        mgr._pump_chain(now=410.0)
        mgr.replies[101]["seen"] = 431.0
        mgr._pump_chain(now=431.0)
        assert len(sent) == 1
    finally:
        _cleanup(mgr)


def test_cross_group_hides_report_and_no_self_return(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(
        tmp_path, monkeypatch,
        replies={101: _reply("진행", status="답하는 중", sig="s0", streaming=True, seen=100.0)},
    )
    sent = []
    mgr.assign_line_send = lambda plan, **kw: (sent.append(plan), {"ok": True, "name": plan["who"]})[1]
    try:
        # 다른 그룹(P3=164)으로 갈 때 끝 보고는 안 들어감
        mgr.add_chain("P1", "164 검토해 줘", now=100.0)
        mgr.replies[101] = _reply(DONE_TEXT, status="끝남", sig="s1", seen=110.0)
        mgr._pump_chain(now=110.0)
        mgr.replies[101]["seen"] = 131.0
        mgr._pump_chain(now=131.0)
        assert len(sent) == 1
        assert sent[0]["who_key"] == "P3"
        assert "MR !127" in sent[0]["message"]
        assert "앞 일의 끝 보고:" not in sent[0]["message"]

        # 뒷글에 T101 이 있고 T101 대화가 앞 계정(P1) 것일 때 P1 로 되돌아가지 않음
        sent.clear()
        mgr.add_chain("P1", "T101 정리해 줘", now=200.0)
        mgr.replies[101] = _reply("다음 일. " + DONE_TEXT, status="끝남", sig="s2", seen=210.0)
        mgr._pump_chain(now=210.0)
        mgr.replies[101]["seen"] = 231.0
        mgr._pump_chain(now=231.0)
        assert len(sent) == 1
        assert sent[0]["who_key"] == "P2"   # 같은 그룹(홈페이지)의 다른 계정
        assert "앞 일의 끝 보고:" in sent[0]["message"]
    finally:
        _cleanup(mgr)


def test_no_account_sets_ready_and_retries_every_60s(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(
        tmp_path, monkeypatch,
        replies={
            101: _reply("진행", status="답하는 중", sig="s0", streaming=True, seen=100.0),
            102: _reply("작업 중", status="답하는 중", sig="p2-run", streaming=True, seen=100.0),
        },
    )
    sent = []
    mgr.assign_line_send = lambda plan, **kw: (sent.append(plan), {"ok": True, "name": plan["who"]})[1]
    try:
        r = mgr.add_chain("P1", "검토해 줘", now=100.0)
        tid = r["tid"]

        # P1 완료, 같은 그룹 P2 는 바쁨 → ready=True, fired 없음, prev 저장
        mgr.replies[101] = _reply(DONE_TEXT, status="끝남", sig="s1", seen=110.0)
        mgr._pump_chain(now=110.0)
        mgr.replies[101]["seen"] = 131.0
        mgr._pump_chain(now=131.0)
        assert sent == []
        after = mgr.cfg["todo_items"][tid]["after"]
        assert after.get("ready") is True
        assert not after.get("fired")
        assert after["prev"]["refs"] == ["MR !127"]

        # 그 사이 P1 이 새 일을 시작해도, 60초 전에는 재시도 안 함
        mgr.replies[101] = _reply("새 일", status="답하는 중", sig="s2", streaming=True, seen=150.0)
        mgr.replies[102] = _reply("끝", status="끝남", sig="p2-done", seen=150.0)
        mgr._pump_chain(now=180.0)
        assert sent == []

        # 60초 지나면(131+60=191) P2 로 전송하고 처음 끝난 때의 prev 유지
        mgr._pump_chain(now=192.0)
        assert len(sent) == 1
        assert sent[0]["who_key"] == "P2"
        assert "MR !127" in sent[0]["message"]
        assert tid not in mgr.cfg["todo_items"]
    finally:
        _cleanup(mgr)


def test_fired_left_on_restart_is_not_resent(qapp, tmp_path, monkeypatch):
    items = {}
    r = chain.add(items, {"key": "P1", "name": "167", "group": "홈페이지"}, "sid:P1", "s0", "163 검토해 줘", "홈페이지", 100.0)
    items[r["tid"]]["after"]["fired"] = True

    mgr = _make_manager(tmp_path, monkeypatch, todo_items=items)
    sent = []
    mgr.assign_line_send = lambda plan, **kw: (sent.append(plan), {"ok": True, "name": plan["who"]})[1]
    try:
        # _init_answer_flow 안에서 _check_chain_unsure 가 돌았다
        assert sent == []
        assert "after" not in mgr.cfg["todo_items"][r["tid"]]
        assert mgr.cfg["todo_items"][r["tid"]]["state"] == "todo"
        assert any("보냈는지 확인 못 함" in msg for _h, msg in mgr.notes)
    finally:
        _cleanup(mgr)


def test_writer_role_false_and_stale_and_expiry(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(
        tmp_path, monkeypatch,
        writer_role=False,
        replies={101: _reply("진행", status="답하는 중", sig="s0", streaming=True, seen=100.0)},
    )
    sent = []
    mgr.assign_line_send = lambda plan, **kw: (sent.append(plan), {"ok": True, "name": plan["who"]})[1]
    try:
        r = mgr.add_chain("P1", "163 검토해 줘", now=100.0)
        mgr.replies[101] = _reply(DONE_TEXT, status="끝남", sig="s1", seen=110.0)
        mgr._pump_chain(now=110.0)
        mgr.replies[101]["seen"] = 140.0
        mgr._pump_chain(now=140.0)
        assert sent == []

        # writer_role 켜도 90초 넘은 읽기는 안 믿음
        mgr.writer_role = True
        mgr._pump_chain(now=250.0)
        assert sent == []

        # 24시간 넘으면 만료 → after 만 떼고 '적어 둔 일'로 남김
        mgr._pump_chain(now=100.0 + 24 * 3600 + 5)
        assert sent == []
        assert "after" not in mgr.cfg["todo_items"][r["tid"]]
        assert mgr.cfg["todo_items"][r["tid"]]["state"] == "todo"
    finally:
        _cleanup(mgr)


def test_nested_chain_uses_add_chain_and_deletes_old(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(
        tmp_path, monkeypatch,
        replies={101: _reply("진행", status="답하는 중", sig="s0", streaming=True, seen=100.0)},
    )
    sent = []
    mgr.assign_line_send = lambda plan, **kw: (sent.append(plan), {"ok": True, "name": plan["who"]})[1]
    try:
        # P3(다른 그룹) 도 중첩 잇기로 정확히 찾아 이어 건다
        r = mgr.add_chain("P1", "164 끝나면 정리해 줘", now=100.0)
        mgr.replies[101] = _reply(DONE_TEXT, status="끝남", sig="s1", seen=110.0)
        mgr._pump_chain(now=110.0)
        mgr.replies[101]["seen"] = 131.0
        mgr._pump_chain(now=131.0)
        assert sent == []
        assert r["tid"] not in mgr.cfg["todo_items"]
        rows = mgr.chain_rows()
        assert len(rows) == 1
        assert rows[0]["after"] == "P3"
        assert rows[0]["text"] == "정리해 줘"
    finally:
        _cleanup(mgr)


def test_failed_send_does_not_duplicate_todo(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(
        tmp_path, monkeypatch,
        replies={101: _reply("진행", status="답하는 중", sig="s0", streaming=True, seen=100.0)},
    )
    try:
        # assign_line_send 가 이미 새 todo 를 만들고 실패 돌려줌 → 앞 잇기 항목 삭제(총 1개)
        def _fail_with_todo(plan, **kw):
            mgr.cfg["todo_items"]["newtid000001"] = {"text": "새로 적음", "group": "홈페이지", "state": "todo"}
            return {"ok": False, "status": "error", "todo_id": "newtid000001", "why": "실패"}

        mgr.assign_line_send = _fail_with_todo
        r1 = mgr.add_chain("P1", "163 실패 시험1", now=100.0)
        mgr.replies[101] = _reply(DONE_TEXT, status="끝남", sig="s1", seen=110.0)
        mgr._pump_chain(now=110.0)
        mgr.replies[101]["seen"] = 131.0
        mgr._pump_chain(now=131.0)
        assert r1["tid"] not in mgr.cfg["todo_items"]
        assert list(mgr.cfg["todo_items"].keys()) == ["newtid000001"]

        # assign_line_send 가 새 todo 를 만들지 않고 실패 → after 만 떼고 적어 둔 일로 남김
        mgr.assign_line_send = lambda plan, **kw: {"ok": False, "status": "line_up_rejected", "why": "꽉 참"}
        r2 = mgr.add_chain("P1", "163 실패 시험2", now=200.0)
        mgr.replies[101] = _reply("다음 일. " + DONE_TEXT, status="끝남", sig="s2", seen=210.0)
        mgr._pump_chain(now=210.0)
        mgr.replies[101]["seen"] = 231.0
        mgr._pump_chain(now=231.0)
        assert r2["tid"] in mgr.cfg["todo_items"]
        assert "after" not in mgr.cfg["todo_items"][r2["tid"]]
        assert mgr.cfg["todo_items"][r2["tid"]]["state"] == "todo"
    finally:
        _cleanup(mgr)


def test_card_send_chain_rows_remove_and_dashboard_actions(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch, memos={"M1"})
    try:
        # 카드 Enter 두 번 흐름: _send_assign_from_card 로 chain 등록
        ctx = mgr.assign_context()
        p = al.plan("167 끝나면 163 검토해 줘", ctx)
        assert mgr._send_assign_from_card(p) is True
        rows = mgr.chain_rows()
        assert len(rows) == 1
        assert rows[0]["after"] == "P1"
        assert rows[0]["after_name"] == "167"
        assert rows[0]["to"] == "163"
        assert rows[0]["text"] == "163 검토해 줘"
        assert rows[0]["ready"] is False

        # dashboard actions: chain_add / chain_remove
        class _Dash:
            def __init__(self):
                self.actions = queue.Queue()

        mgr.dashboard = _Dash()
        mgr.dashboard.actions.put({"action": "chain_add", "key": "M1", "hwnd": 0, "text": "메모 거절"})
        mgr.dashboard.actions.put({"action": "chain_add", "key": "NOPE", "hwnd": 0, "text": "모르는 계정"})
        mgr.dashboard.actions.put({"action": "chain_add", "key": "P1", "hwnd": 0, "text": "정리해 줘"})
        mgr.handle_dashboard_actions()
        rows = mgr.chain_rows()
        assert len(rows) == 2
        assert rows[1]["to"] == ""
        assert rows[1]["text"] == "정리해 줘"

        tid0 = rows[0]["id"]
        mgr.dashboard.actions.put({"action": "chain_remove", "key": "", "hwnd": 0, "id": tid0})
        mgr.handle_dashboard_actions()
        assert "after" not in mgr.cfg["todo_items"][tid0]
        assert mgr.cfg["todo_items"][tid0]["state"] == "todo"
        assert len(mgr.chain_rows()) == 1

        # 마지막 하나까지 빼면 타이머 멈춤
        assert mgr.chain_remove(mgr.chain_rows()[0]["id"]) is True
        assert mgr._chain_timer.isActive() is False
    finally:
        _cleanup(mgr)


def test_add_chain_rejections(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch, memos={"M1"}, excluded={"E1"})
    try:
        assert mgr.add_chain("NOPE", "글")["ok"] is False
        assert mgr.add_chain("M1", "글")["ok"] is False
        assert mgr.add_chain("E1", "글")["ok"] is False
        assert mgr.add_chain("P1", "   ")["ok"] is False
    finally:
        _cleanup(mgr)


CHAT_OLD = "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"


def _look(mgr, reply, *times, url=None):
    if url is not None:
        mgr.windows[101]["chat_url"] = url
    mgr.replies[101] = reply
    for t in times:
        mgr.replies[101]["seen"] = t
        mgr._pump_chain(now=t)


def test_opening_an_old_finished_chat_is_not_a_new_answer(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    sent = []
    mgr.assign_line_send = lambda plan, **kw: (sent.append(plan), {"ok": True, "name": plan["who"]})[1]
    try:
        r = mgr.add_chain("P1", "163 검토해 줘", now=100.0)
        after = mgr.cfg["todo_items"][r["tid"]]["after"]
        assert DONE_TEXT not in str(after)   # 답 글은 공유 설정에 안 남음
        _look(mgr, _reply("옛 일. " + DONE_TEXT, sig="old"), 110.0, 140.0, 180.0, url=CHAT_OLD)
        assert sent == []
        # 같은 답이 상태만 바뀐 것도 새 답이 아님
        _look(mgr, _reply(DONE_TEXT, sig="다른 상태"), 200.0, 230.0, 260.0, url=CHAT_167)
        assert sent == []
        # 그 대화에서 답하는 것을 보고 나서 끝나면 이음(같은 글이어도)
        _look(mgr, _reply("하는 중", status="답하는 중", streaming=True), 270.0, url=CHAT_OLD)
        assert after["run"] == CHAT_OLD
        _look(mgr, _reply(DONE_TEXT), 280.0, 301.0)
        assert len(sent) == 1
    finally:
        _cleanup(mgr)


def test_account_closed_when_chained_needs_to_be_seen_working(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch, windows={102: {"key": "P2", "folder": "P2", "chat_url": ""}}, replies={})
    sent = []
    mgr.assign_line_send = lambda plan, **kw: (sent.append(plan), {"ok": True, "name": plan["who"]})[1]
    try:
        assert mgr.add_chain("P1", "163 검토해 줘", now=100.0)["ok"]
        mgr.windows[101] = {"key": "P1", "folder": "P1", "chat_url": CHAT_167}
        _look(mgr, _reply(DONE_TEXT), 110.0, 140.0, 180.0)
        assert sent == []
        _look(mgr, _reply("해 줘", who="나", status="보낸 뒤 대기"), 190.0)
        mgr._chain_watch = chain.TurnWatch()   # 그사이 매니저가 다시 켜져도 '답하는 것을 봤음'은 남음
        _look(mgr, _reply("새 일. " + DONE_TEXT), 200.0, 221.0)
        assert len(sent) == 1
    finally:
        _cleanup(mgr)


def test_chained_window_is_kept_open_and_manual_assign_drops_chain(qapp, tmp_path, monkeypatch):
    import work_board
    mgr = _make_manager(tmp_path, monkeypatch)
    monkeypatch.setattr(cp, "is_foreground_window", lambda h: False)
    mgr.front_target = lambda key: True
    mgr.pending_continue, mgr._resume_reply_watch = {}, {}
    mgr._resume_typing_active, mgr._resume_typing_queue = None, []
    mgr.resume_session = None
    try:
        assert mgr._window_slot_info(101, 100.0)["queued"] is False
        tid = mgr.add_chain("P1", "163 검토해 줘", now=100.0)["tid"]
        assert mgr._window_slot_info(101, 100.0)["queued"] is True
        work_board.set_state(mgr.cfg["todo_items"], tid, "doing", sid="sid:P2")
        assert "after" not in mgr.cfg["todo_items"][tid] and mgr.chain_rows() == []
    finally:
        _cleanup(mgr)
