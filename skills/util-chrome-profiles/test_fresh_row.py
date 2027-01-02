"""ISSUE-229 끝난 대화는 세로줄에서 '새 일 받기' · 작업자 답 빠짐없이 읽기."""
from datetime import datetime, timedelta

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import chat_watch
import chrome_profiles as cp
from side_bar import card_line, group_summary
from test_chrome_profiles_ui import _make_manager


OLD, TOP = "https://claude.ai/chat/00000000-0000-0000-0000-00000000000a", "https://claude.ai/chat/00000000-0000-0000-0000-00000000000b"
DONE = "작업 마쳤습니다.\n사용자가 결정하거나 해줄 일: 없음"


@pytest.mark.parametrize("text", [
    DONE,
    DONE + " 오후 8:40",
    DONE + " 12월 24일",
    DONE + " 12월 24일 오후 8:28 주간 한도의 77%를 사용했습니다",
    "[상태] 완료 · 선생님 확인: 없음",
    "[상태] 하는 일: T134 링크 / 끝낸 것: 병합 / 다음: 없음 / 막힘: 없음\n④ 사용자가 결정하거나 해줄 일: 없음",       # 184
    DONE + "\n선생님 확인: 옵시디언 자료 index 의 학년·내용 칸을 보시면 됩니다.",                                # 192·193
    DONE + "\n[상태] T123 claude-web-194 완료: 8권 채움, !113 병합, 남은 일 없음",                              # 194
    "마감은 12월 24일입니다. " + DONE + " 12월 24일",
])
def test_ready_for_new_work_positive(text):
    assert cp.ready_for_new_work(text)


@pytest.mark.parametrize("text", [
    "",
    "마감은 12월 24일입니다",
    "작업을 마쳤습니다.",                                                          # 하실 일을 안 적음 — 모르면 False
    "[상태] 완료 · 선생님 확인: 시트에 둘 비율을 정하시면 됩니다",                     # 171
    "[상태] 완료 · 선생님 확인: 두 방안 중 골라 주세요",
    "[상태] 완료 · 선생님 확인: 휴대폰에서 「선택해제」가 눌리는지 봐 주세요.",          # 164
    "[상태] 끝낸 것: 고침 / 다음: 실제 기기 확인 / 막힘: 없음\n선생님 확인: 없음",
    "[상태] 끝낸 것: 고침 / 막힘: 합치기 승인 대기\n해줄 일: 없음",
    "[할 일] 전달→182: 재검토 부탁합니다\n선생님 확인: 없음 (시험은 총괄이 합니다)",     # 181
    DONE + "\n다만 이름을 A 로 할까요?",
    DONE + "\n명령을 돌려 주세요",
    "해주실 일: claude-web-1427 에게 “검토 댓글 반영해줘” 라고 말해 주세요",            # 182
    DONE + " 사용량 제한이 초기화되는 시각: 오후 8:10",
])
def test_ready_for_new_work_negative(text):
    assert not cp.ready_for_new_work(text)


BYE = "마음에 드셔서 다행입니다. 수업에서 써 보시다가 어려워하는 곳이 있으면 그 화면과 함께 알려 주세요. 12월 24일 오후 2:43"


@pytest.mark.parametrize("mine,reply,ready", [
    ("좋다 12월 24일 오후 2:42", BYE, True),                                        # 163
    ("고마워!", "도움이 되어 기쁩니다.", True),
    ("", BYE, False),
    ("좋은데 글씨를 키워 줘", BYE, False),
    ("좋아 그럼 합쳐도 돼?", BYE, False),
    ("좋다", "다행입니다. 남은 일은 합치기입니다.", False),
    ("좋다", "그럼 다음 항목을 고치겠습니다.", False),
    ("됐어", "네. 배경은 파랑으로 할까요?", False),
])
def test_goodbye_after_thanks_is_finished(mine, reply, ready):
    assert cp.ready_for_new_work(reply, mine) is ready


CONSULT = ('선생님이 "어떻게 하면 좋을지 같이 정해 보자"고 하신 질문이야. 상담이라 작업판에 올리지 말고, 파일·시트는 고치지 마.')
CONSULT_REPLY = """4) 빠진 것: 보류를 깨는 조건이 나오면 "그때 본다"뿐입니다.
[상태] 상담 답변 완료. 파일·시트·작업판은 고치지 않았습니다.
선생님 확인: 시트 AE9 옆에 둘 "줄일 비율·추가 매수 여부"를 정하시면 됩니다(지금 고친 것은 없음)."""


@pytest.mark.parametrize("mine,reply,ready", [
    (CONSULT, CONSULT_REPLY, True),                                   # 171 — 총괄이 물은 것, 답은 총괄이 모음
    ("하이닉스 어떻게 할까? 상담이야", CONSULT_REPLY, False),          # 선생님이 직접 물으심
    (CONSULT, CONSULT_REPLY.replace("상담 답변 완료", "진행 중"), False),
    ("선생님이 하신 말씀대로 고쳐 줘", CONSULT_REPLY, False),
])
def test_consult_asked_by_chief_is_not_teachers_todo(mine, reply, ready):
    assert cp.ready_for_new_work(reply, mine) is ready
    info = {"streaming": False, "messages": [{"who": "나", "text": mine}, {"who": "Claude", "text": reply}]}
    assert cp.reply_status(info) == ("끝남" if ready else "내 답 필요")


def chat(text, *, full=None, who="Claude", mine="해 줘", streaming=False):
    return {"messages": [{"who": "나", "text": mine}, {"who": who, "text": text, "full": full or text}], "streaming": streaming}


def test_uses_full_text_because_list_lines_are_missing_in_text():
    c = chat("사용자가 결정하거나 해줄 일: 선생님 확인: 학년 칸을 보시면 됩니다.",
             full=DONE + "\n선생님 확인: 학년 칸을 보시면 됩니다.")   # 193
    assert cp.chat_ready(c)
    assert cp.reply_status(c) == "끝남" and cp.close_state(c) == "done"
    assert not cp.chat_ready({**c, "streaming": True})
    assert not cp.chat_ready(chat(DONE, who="나"))


@pytest.fixture
def mgr(tmp_path, monkeypatch, qapp):
    m = _make_manager(tmp_path, monkeypatch)
    m.profile_info = {"P1": {}}
    m.windows = {}
    monkeypatch.setattr(m, "is_memo", lambda _key: False)
    monkeypatch.setattr(m, "is_claude_excluded", lambda _key: False)
    monkeypatch.setattr(m, "is_claude_window", lambda _hwnd: True)
    monkeypatch.setattr(m, "save", lambda *a, **k: None)
    monkeypatch.setattr(m, "remember_claude", lambda *a, **k: None)
    monkeypatch.setattr(m, "maybe_auto_task_title", lambda *a, **k: None)
    monkeypatch.setattr(cp, "win_title", lambda _hwnd: "끝난 일 - Claude")
    monkeypatch.setattr(cp, "is_foreground_window", lambda _hwnd: False)
    monkeypatch.setattr(cp, "confirm_signal", lambda *_a, **_kw: None)
    monkeypatch.setattr(cp, "automation_log", lambda *_a, **_kw: None)
    yield m
    m.windows = {}
    m.close()


def open_window(m, c, url=OLD):
    m.windows = {42: {"key": "P1", "chat_url": url, "folder": "x"}}
    m.replies = {}
    m.update_reply(42, c)


def card(m):
    return m.dashboard_card("P1", datetime.now(), [])


def test_open_card_fresh_only_when_nothing_else_waits(mgr, monkeypatch):
    open_window(mgr, chat("[상태] 하는 일: T1 / 끝낸 것: 병합 / 다음: 없음 / 막힘: 없음\n해줄 일: 없음"))
    assert card(mgr)["fresh"] and card(mgr)["finished"]          # [상태] 줄을 쓴 계정도 🆕
    monkeypatch.setattr(cp, "is_foreground_window", lambda _hwnd: True)
    assert not card(mgr)["fresh"]
    monkeypatch.setattr(cp, "is_foreground_window", lambda _hwnd: False)
    with monkeypatch.context() as mp:
        mp.setattr(mgr, "line_up_rows", lambda _key: [{"tid": "t"}])
        assert not card(mgr)["fresh"]
    open_window(mgr, chat("작업을 이어서 하겠습니다."))
    assert not card(mgr)["fresh"]


def test_newer_unread_chat_on_top_blocks_fresh(mgr):
    """164: 떠 있던 옛 대화는 끝났지만 목록 맨 위에 다른 대화가 있다."""
    open_window(mgr, chat(DONE))
    mgr.note_recent_chats("P1", [{"url": OLD, "title": "도장"}, {"url": TOP, "title": "T184"}])
    assert card(mgr)["fresh"]
    mgr.note_recent_chats("P1", [{"url": TOP, "title": "T184"}, {"url": OLD, "title": "도장"}])
    assert not card(mgr)["fresh"]
    record = mgr.window_close_record(42, fresh=False)
    assert record["ready"] and record["top"] == {"url": TOP, "title": "T184"}
    assert not cp.record_finished(record)                        # 빈 새 대화로 열지 않는다
    mgr.cfg["closed_states"] = {mgr.sid("P1"): record}
    mgr.windows = {}
    assert [(k, u) for k, u, _r in mgr.spent_targets()] == [("P1", TOP)]
    # 맨 위 대화도 끝났다고 읽은 적이 있으면(193) 새 일을 줘도 된다
    open_window(mgr, chat(DONE))
    mgr.cfg.setdefault("chat_history", {}).setdefault(mgr.sid("P1"), {})[TOP] = {"title": "T184", "ready": True}
    assert card(mgr)["fresh"]


def test_history_remembers_ready_per_chat():
    history = {}
    chat_watch.note_chats(history, "s", [{"url": OLD, "title": "a", "ready": True}])
    chat_watch.note_chats(history, "s", [{"url": OLD, "title": "a"}])
    assert history["s"][OLD]["ready"] is True                    # 목록에서만 본 것은 그대로
    chat_watch.note_chats(history, "s", [{"url": OLD, "title": "a", "ready": False}])
    assert history["s"][OLD]["ready"] is False


def test_blank_window_shows_chat_left_behind(mgr):
    mgr.windows = {42: {"key": "P1", "chat_url": None, "folder": "x"}}
    mgr.replies = {}
    mgr.update_reply(42, {"messages": [], "streaming": False})
    mgr.note_recent_chats("P1", [{"url": TOP, "title": "T184 수모형"}])
    c = card(mgr)
    assert c["left_chat"]["url"] == TOP and "↩ T184 수모형" in card_line(c)["text"]


def test_closed_account_fresh_after_usage_returns(mgr, monkeypatch):
    open_window(mgr, chat(DONE))
    record = mgr.window_close_record(42, fresh=False)
    mgr.cfg["closed_states"] = {mgr.sid("P1"): record}
    mgr.windows = {}
    assert card(mgr)["fresh"]
    assert card_line(card(mgr))["text"].startswith("🆕")          # 닫힌 계정의 kind 는 'stopped' — 그래도 🆕
    monkeypatch.setattr(mgr, "spent_waiting", lambda *_a: datetime.now() + timedelta(hours=1))
    assert not card(mgr)["fresh"]


def test_not_finished_mark_lasts_until_new_reply(mgr):
    open_window(mgr, chat(DONE))
    mgr.mark_not_fresh("P1")
    assert not card(mgr)["fresh"]
    mgr.cfg["closed_states"] = {mgr.sid("P1"): mgr.window_close_record(42, fresh=False)}
    mgr.windows = {}
    assert not card(mgr)["fresh"]                                # 닫아도 표시가 남는다
    open_window(mgr, chat("다른 것도 " + DONE))
    assert card(mgr)["fresh"]


def test_fresh_line_hides_old_title_and_counts_group():
    card = {"key": "k", "name": "1427", "open": True, "kind": "done", "fresh": True,
            "chat_title": "old title", "finished": True}
    row = card_line(card)
    assert row["text"] == "🆕 1427 · 새 일 받기"
    assert "old title" not in row["text"]
    assert "지난 일: old title" in row["tooltip"]
    assert "🆕1" in group_summary([card])


@pytest.mark.parametrize("draft,text,front,moves", [
    ("", DONE, 42, True), ("쓰던 글", DONE, 42, False), (None, DONE, 42, False),
    ("", "이어서 하겠습니다.", 42, True), ("", "", 42, False), ("", DONE, 7, False)])
def test_new_chat_menu_rechecks_then_moves_same_tab(mgr, monkeypatch, draft, text, front, moves):
    class Signal:
        def connect(self, callback): self.callback = callback

    class Job:
        def __init__(self, work): self.work, self.signals = work, type("Signals", (), {"finished": Signal()})()

    class Pool:
        @staticmethod
        def globalInstance(): return Pool()
        @staticmethod
        def start(job): job.signals.finished.callback((True, job.work(), None, 0))

    moved, told = [], []
    mgr.windows = {42: {"key": "P1", "chat_url": OLD}}
    monkeypatch.setattr(mgr, "default_project_of", lambda _key: (None, ""))
    monkeypatch.setattr(mgr.popup, "show_text", lambda text, _sec: told.append(text))
    monkeypatch.setattr(cp, "activate", lambda _hwnd: True)
    monkeypatch.setattr(cp, "BackgroundCall", Job)
    monkeypatch.setattr(cp, "QThreadPool", Pool)
    monkeypatch.setattr(cp.quiet_view, "read", lambda _hwnd, reader, _done: reader())
    monkeypatch.setattr(cp, "page_url", lambda _hwnd: OLD)
    monkeypatch.setattr(cp, "read_messages", lambda _hwnd: chat(text, streaming=not text))   # 글 ""  = 답하는 중
    monkeypatch.setattr(cp, "read_input_draft", lambda _hwnd: draft)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: front)
    monkeypatch.setattr(cp, "get_clipboard", lambda: None)
    monkeypatch.setattr(cp, "navigate", lambda hwnd, url, timeout, sent: moved.append((hwnd, url)) or sent.append(True))
    mgr.open_new_chat("P1", 42)                                  # 누르기가 아니라 오른쪽 메뉴에서만(ISSUE-299)
    assert moved == ([(42, cp.NEW_CHAT_URL)] if moves else [])
    assert bool(told) is not moves                               # 안 옮기면 까닭을 알린다


def test_closed_fresh_account_uses_fresh_chat_path(tmp_path, monkeypatch, qapp):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        calls = []
        mgr.profile_info = {"P1": {}}
        mgr.windows = {}
        monkeypatch.setattr(mgr, "is_memo", lambda _key: False)
        monkeypatch.setattr(mgr, "open_fresh_chats", lambda keys, **kw: calls.append((keys, kw)))
        monkeypatch.setattr(cp, "confirm_signal", lambda *_a, **_kw: None)
        mgr.open_new_chat("P1", 0)
        assert calls == [(["P1"], {"solo": True})]
    finally:
        mgr.close()


def test_dashboard_chat_exports_full_message(tmp_path, monkeypatch, qapp):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {42: {"key": "P1"}}
        mgr.replies = {42: {"status": "끝남", "chat": {"messages": [
            {"who": "Claude", "text": "short", "full": "complete list"}
        ]}}}
        assert mgr.dashboard_chats()[42]["messages"][0]["full"] == "complete list"
    finally:
        mgr.close()


def test_unread_wakes_after_30_seconds_once_per_window_interval(tmp_path, monkeypatch, qapp):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        wakes = []
        mgr.windows = {42: {"key": "P1", "chat_url": "https://claude.ai/chat/old"}}
        mgr.replies = {}
        monkeypatch.setattr(mgr, "is_claude_window", lambda _hwnd: True)
        monkeypatch.setattr(cp, "is_foreground_window", lambda _hwnd: False)
        monkeypatch.setattr(mgr, "wake_stalled", lambda hwnd, minutes: wakes.append((hwnd, minutes)))
        mgr.check_unread_wake(42, now=10000)
        mgr.check_unread_wake(42, now=10029)
        assert wakes == []
        mgr.check_unread_wake(42, now=10030)
        mgr.check_unread_wake(42, now=10031)
        assert wakes == [(42, 0)]
        mgr.check_unread_wake(42, now=10631)
        assert wakes == [(42, 0), (42, 0)]
    finally:
        mgr.close()


# ───── ISSUE-238: 187 '계속'을 눌러야 하는 창 · 164 마침 인사 뒤 ─────
NOTICE = "무료 사용량이 소진되어 일시 중지되었습니다. 계속하면 Claude가 멈춘 지점부터 이어서 진행합니다."
CUT_187 = "「찍어서 비교하기」를 넣고 시험하겠습니다. " + NOTICE + " 12월 24일 오후 3:23"
CLOSED_164 = ("다행입니다. 혹시 휴대폰이나 태블릿에서 「선택해제」가 눌리는 것을 확인하셨다는 뜻이면, 어떤 기기였는지 알려 주세요. "
              "일지에 ✅(선생님 실제 기기 확인)로 적어 두겠습니다. 그냥 마치자는 뜻이면 더 하실 일은 없습니다.")


def _talk(mine, text):
    return {"streaming": False, "messages": [{"who": "나", "text": mine}, {"who": "Claude", "text": text, "full": text}]}


def test_cut_answer_is_waiting_for_continue_not_done():
    import usage_pause
    assert usage_pause.is_no_time_spent(NOTICE) and cp.cut_by_usage(NOTICE)   # 두 곳이 같은 안내를 아는가
    chat = _talk("놓고 나서 찍던가 해야지", CUT_187)
    assert cp.reply_status(chat) == "일시 중지" and cp.close_state(chat) == "interrupted" and not cp.chat_ready(chat)
    kind, note = cp.work_kind(True, "일시 중지", chat, None, None, datetime.now())
    assert kind == "stopped" and "'계속'" in note
    quoted = _talk("왜 멈췄어?", f"화면에 「{NOTICE}」가 떠서 멈췄던 것입니다. 지금은 이어서 고쳤고 시험도 모두 통과했으며 저장소에 올려 두었습니다.")
    assert cp.reply_status(quoted) == "끝남"                                  # 답 속에서 그 문구를 말한 것


def test_wrong_done_record_is_repaired_before_auto_resume(tmp_path, monkeypatch, qapp):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        record = {"state": "done", "last": CUT_187, "title": "곱셈"}
        fine = {"state": "done", "last": DONE, "title": "끝난 일"}
        monkeypatch.setattr(mgr, "spent_targets", lambda _n: [("a", "", record), ("b", "", fine)])
        monkeypatch.setattr(mgr, "spent_open_targets", lambda _n: [])
        seen = []
        monkeypatch.setattr(cp.auto_resume, "should_run", lambda *a: (seen.append(a[3]), (False, "시험"))[1])
        monkeypatch.setattr(mgr, "group_of_key", lambda _k: "홈페이지")
        mgr._run_auto_resume(datetime.now().timestamp())
        assert record["state"] == "interrupted" and fine["state"] == "done"
        assert seen == [1]   # 이어서 대상은 끊긴 것 하나뿐
    finally:
        mgr.close()


@pytest.mark.parametrize("mine,text,ready", [
    ("되었다 오전 6:34", CLOSED_164, True),
    ("되었다", CLOSED_164.replace("알려 주세요.", "알려 주시겠어요?"), False),      # 진짜 물음
    ("이것도 고쳐 줘", CLOSED_164, False),                                       # 마침 인사가 아님
    ("되었다", "좋습니다. 색을 정해 주세요. 그 밖에 더 하실 일은 없습니다.", False)])
def test_closing_words_after_thanks(mine, text, ready):
    chat = _talk(mine, text)
    assert cp.chat_ready(chat) is ready
    assert cp.reply_status(chat) == ("끝남" if ready else "내 답 필요")
