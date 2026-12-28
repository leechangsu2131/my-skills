"""ISSUE-243 바뀐 창·앞 창을 먼저 읽기 · 새 일 적는 화면은 프로젝트 이름으로 · 풀린 소진을 ⏸ 로 두지 않기."""
from datetime import datetime, timedelta

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import chrome_profiles as cp
from side_bar import card_line
from test_chrome_profiles_ui import qapp  # noqa: F401
from test_fresh_row import DONE, OLD, card, chat, mgr, open_window  # noqa: F401

PROJECT = "claude.ai/project/01a21163-e55c-77e5-abad-93760f63ce3c"


# ── 먼저 읽기 ──
@pytest.fixture
def quick(mgr, monkeypatch):  # noqa: F811
    mgr.windows = {h: {"key": "P1", "chat_url": OLD} for h in range(1, 10)}
    mgr.replies = {}
    mgr.reply_box.setChecked(True)
    mgr.scanner.busy = True
    mgr.scanner.hurry.clear()
    mgr.front = 0
    monkeypatch.setattr(cp, "foreground_root_window", lambda: mgr.front)
    yield mgr
    mgr.scanner.busy = False
    mgr.scanner.hurry.clear()


def read(m, **titles):
    m._note_hurried({int(h[1:]): {"title": t} for h, t in titles.items()})


def test_changed_window_is_read_next_once(quick):
    old, new = {1: "가 - Claude", 2: "나 - Claude"}, {1: "가 - Claude", 2: "깃랩투자 - Claude"}
    quick._hurry_reads(old, 0)
    read(quick, h1="가 - Claude", h2="나 - Claude")
    assert quick._hurry_reads(old, 10) == []
    assert quick._hurry_reads(new, 11) == []          # 여는 중일 수 있다 — 두 번 같을 때
    assert quick._hurry_reads(new, 12) == [2] and list(quick.scanner.hurry) == [2]
    assert quick._hurry_reads(new, 13) == []
    read(quick, h2="깃랩투자 - Claude")
    assert quick._hurry_reads(new, 60) == []


def test_window_brought_to_front_is_read_next(quick):
    titles = {1: "가 - Claude", 2: "나 - Claude", 3: "네이버"}
    quick._hurry_reads(titles, 0)
    read(quick, h1="가 - Claude", h2="나 - Claude")
    quick.front = 2
    assert quick._hurry_reads(titles, 10) == [2]
    assert quick._hurry_reads(titles, 30) == []
    quick.front = 3
    assert quick._hurry_reads(titles, 40) == []       # Claude 창이 아님


def test_many_changed_windows_do_not_all_jump_the_queue(quick):
    titles = {h: f"{h} - Claude" for h in range(1, 10)}
    quick.front = 4
    quick._hurry_reads(titles, 0)
    assert quick._hurry_reads(titles, 1) == [4]


def test_empty_first_look_at_a_chat_is_read_again_three_times(quick):
    titles = {1: "가 - Claude"}
    quick._hurry_reads(titles, 0)
    read(quick, h1="가 - Claude")
    quick.replies = {1: {"status": "메시지 없음"}}
    assert [bool(quick._hurry_reads(titles, 10 * n)) for n in range(1, 6)] == [True, True, True, False, False]


def test_idle_scanner_starts_right_away(quick, monkeypatch):
    started = []
    monkeypatch.setattr(quick, "start_scan", lambda: started.append(1))
    quick.scanner.busy = False
    quick._hurry_reads({1: "가 - Claude"}, 0)
    quick._hurry_reads({1: "가 - Claude"}, 1)
    assert started == [1]


def test_scanner_takes_hurried_window_before_the_rest(monkeypatch):
    scanner = cp.TextScanner()
    parts, done, order = [], [], []
    scanner.part.connect(parts.append)
    scanner.done.connect(done.append)

    def text(h):
        order.append(h)
        if h == 1:
            scanner.hurry.extend([3, 9])   # 읽는 동안 화면 스레드가 넣음 — 9 는 이번 바퀴에 없던 새 창
        return f"글{h}"

    monkeypatch.setattr(cp, "win_title", lambda h: f"제목{h}")
    monkeypatch.setattr(cp, "page_url", lambda h: "https://example.com")
    monkeypatch.setattr(cp, "page_text", text)
    monkeypatch.setattr(cp, "read_messages", lambda h: None)
    monkeypatch.setattr(cp, "find_claude_tab", lambda h: None)
    monkeypatch.setattr(cp, "is_foreground_window", lambda h: False)
    scanner._run([1, 2, 3])
    assert order == [1, 3, 9, 2]
    assert [list(p) for p in parts] == [[1, 3], [9]] and [list(d) for d in done] == [[2]]
    assert parts[0][3]["hurried"] and parts[0][3]["title"] == "제목3" and not done[0][2]["hurried"]


# ── 새 일 적는 화면 ──
def blank(m, monkeypatch, page, title="깃랩투자 - Claude - Chrome"):
    monkeypatch.setattr(cp, "win_title", lambda _h: title)
    m.windows = {42: {"key": "P1", "chat_url": None, "folder": "x", "page": page}}
    m.replies = {}
    m.update_reply(42, {"messages": [], "streaming": False})


@pytest.mark.parametrize("page,title,name", [
    (PROJECT, "깃랩투자 - Claude - Chrome", "깃랩투자"), ("https://" + PROJECT + "?x=1", "깃랩투자 - Claude", "깃랩투자"),
    ("claude.ai/new", "Claude", "새 대화"), ("https://claude.ai/", "Claude", "새 대화"),
    ("claude.ai/settings/profile", "설정 - Claude", ""), ("claude.ai/projects", "프로젝트 - Claude", ""),
    ("claude.ai.example.com/new", "Claude", ""), ("", "Claude", "")])
def test_page_to_start_new_work_keeps_its_name(mgr, monkeypatch, page, title, name):  # noqa: F811
    """12-25 11:15 신고: '깃랩투자' 로 잘 보이다가 다시 읽자 지난 대화 이름으로 돌아갔다."""
    sid = mgr.sid("P1")
    mgr.work_chats_records[sid] = {"url": OLD, "title": "아이스크림미디어 빠진 위험"}
    mgr.cfg.setdefault("chat_history", {})[sid] = {OLD: {"title": "아이스크림미디어 빠진 위험", "status": "끝남", "ready": True}}
    blank(mgr, monkeypatch, page, title)
    mgr.note_recent_chats("P1", [{"url": OLD, "title": "아이스크림미디어 빠진 위험"}])
    c = card(mgr)
    row = card_line(c)
    assert c["start_page"] == name
    if name:
        assert row["icon"] == "🆕" and row["task"] == name and "새 일을 적으면" in row["tooltip"] and "지난 일: 아이스크림" in row["tooltip"]
    else:
        assert row["icon"] == "💤" and "아이스크림" in row["task"]


def test_start_page_never_hides_unfinished_chat(mgr, monkeypatch):  # noqa: F811
    sid = mgr.sid("P1")
    blank(mgr, monkeypatch, PROJECT)
    mgr.note_recent_chats("P1", [{"url": OLD, "title": "하던 일"}])      # 끝났다고 읽은 적 없는 맨 위 대화
    assert "↩ 하던 일" in card_line(card(mgr))["text"]
    mgr.recent_tops = {}
    mgr.work_chats_records[sid] = {"url": OLD, "title": "하던 일"}
    mgr.cfg.setdefault("chat_history", {})[sid] = {OLD: {"title": "하던 일", "status": "내 답 필요"}}
    assert not card(mgr)["start_page"]


def test_start_page_yields_to_board_task():
    row = card_line({"key": "k", "name": "170", "open": True, "kind": "idle", "start_page": "깃랩투자", "task_now": "T12"})
    assert row["icon"] == "💤" and "T12" in row["text"]


# ── 풀린 소진 ──
@pytest.mark.parametrize("state,wait,last", [
    ("done", False, "끝남"), ("asking", False, "내 답 필요"), ("interrupted", False, ""), ("done", True, "일시 중지")])
def test_unread_window_forgets_pause_that_ended(mgr, monkeypatch, state, wait, last):  # noqa: F811
    """12-25 11:13 신고: 09:00 에 풀린 181 을 열자 '⏸ 181 … 08:09 기준'."""
    sid = mgr.sid("P1")
    seen = datetime.now().isoformat(timespec="minutes")
    mgr.windows = {42: {"key": "P1", "chat_url": OLD, "folder": "x"}}
    mgr.replies = {}
    mgr.work_chats_records[sid] = {"url": OLD, "title": "DART"}
    mgr.cfg.setdefault("chat_history", {})[sid] = {OLD: {"title": "DART", "status": "일시 중지", "seen": seen}}
    mgr.cfg["closed_states"] = {sid: {"state": state, "url": OLD, "opened": seen}}
    monkeypatch.setattr(mgr, "spent_waiting", lambda *_a: datetime.now() + timedelta(hours=1) if wait else None)
    got = {}
    monkeypatch.setattr(cp.group_now, "lines", lambda cards, infos, names: got.update(infos) or [])
    c = card(mgr)
    assert c["kind"] == "unread"
    mgr.add_group_now("투자", [c], [])
    assert got["P1"]["last"] == last


def test_closed_account_says_it_is_available_again():
    base = {"key": "k", "name": "181", "open": False, "kind": "stopped", "closed": {"state": "asking", "title": "DART"}}
    assert card_line({**base, "can_resume": True, "kind_note": "풀림 — 열고 이어서"})["hour"] == "풀림"
    assert card_line({**base, "can_resume": False, "pause": "⏸ 14:50까지 (1시간)"})["hour"] == "14시반"


# ── 맡기기: 주소도 못 넣었으면 한 번 더 ──
@pytest.mark.parametrize("tries,idle,ok,calls", [
    ([(False, 0), (True, 1)], 9, True, 2),        # 창을 앞으로 못 가져옴 → 한 번 더
    ([(False, 1)], 9, False, 1),                  # 주소는 넣었는데 안 뜸 — 두 번 보내지 않음
    ([(False, 0)], 0.2, False, 1),                # 사람이 치는 중
    ([(True, 1)], 9, True, 1)])
def test_navigate_again_only_when_address_was_never_entered(monkeypatch, tries, idle, ok, calls):
    left, slept, sent = list(tries), [], []

    def navigate(hwnd, url, ready=None, sent=None):
        done, entered = left.pop(0)
        sent.extend([True] * entered)
        return done

    monkeypatch.setattr(cp, "navigate", navigate)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: idle)
    monkeypatch.setattr(cp.time, "sleep", slept.append)
    monkeypatch.setattr(cp, "confirm_signal", lambda *a, **k: None)
    assert cp.navigate_again(1, "u", sent) is ok
    assert len(tries) - len(left) == calls
