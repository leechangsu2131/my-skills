"""현황판 카드·맡김표에 저장소 작업표 붙이기(ISSUE-046) — 매니저 창 없이 메서드만."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import subprocess
import pytest

pytest.importorskip("PySide6")
import chrome_profiles as cp  # noqa: E402
import item_links as il  # noqa: E402
import task_board as tb  # noqa: E402
from test_task_board import board  # noqa: E402


_CLOCK_CASES = [
    datetime(2026, 12, 3, 12, 0),
    datetime(2026, 12, 31, 23, 59),
    datetime(2027, 1, 1, 0, 1),
    datetime(2027, 1, 2, 10, 2),
    datetime(2027, 1, 2, 12, 38),
    datetime(2027, 1, 2, 23, 59),
]


def _freeze_item_links_now(monkeypatch, now: datetime):
    class _FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return now

    monkeypatch.setattr(il, "datetime", _FixedDatetime)


def card(name, worker="", chat_title="", hwnd=0):
    return {"name": name, "worker": worker, "chat_title": chat_title, "key": f"Profile {name}", "hwnd": hwnd}


def test_board_card_extras():
    fake = SimpleNamespace(task_boards={"홈페이지": board()},
                           cfg={"group_checklists": {"홈페이지": ["mor-3-2-6-perf", "math-3-2-5-perf", "math-3-2-6-perf",
                                                              "라운지 = 라운지 걷기"]}},
                           windows={11: {"key": "Profile 164", "chat_url": "https://claude.ai/chat/aaa"}},
                           chat_items={"https://claude.ai/chat/aaa": {"keys": ["라운지"], "name": "164", "group": "홈페이지",
                                                                      "at": "2099-01-01 00:00", "status": "끝남"}})
    cards = [card("164", chat_title="수행평가 HTML 제작(2) 도덕", hwnd=11), card("163", worker="claude-web-163")]
    todo = []
    out = cp.Manager.board_card_extras(fake, "홈페이지", cards, todo)
    assert cards[0]["tasks"][0].startswith("T58 ") and cards[1]["tasks"][0].startswith("T59 ")
    rows = {r["key"]: r for r in out["checklist"]}
    t53 = rows["mor-3-2-6-perf"]["tasks"][0]
    assert (t53["who"], t53["chat_title"], t53["hwnd"]) == ("164", "수행평가 HTML 제작(2) 도덕", 11)
    assert rows["math-3-2-6-perf"]["tasks"][0]["who"] == "163"
    texts = [t["text"] for t in todo]
    assert any(t.startswith("❗ 홈페이지: math-3-2-5-perf") for t in texts)
    # T53·T58 은 같은 작업자(164)의 일이고 둘 다 '선생님'(확인 대기) — 두 곳에서 맡은 게 아님(ISSUE-087)
    assert not any(t.startswith("⚠ 홈페이지: mor-3-2-6-perf") for t in texts)
    # 저장소에 없는 항목도 대화로 — 열린 창이면 그 창 번호가 붙고, '작업표엔 없음' 📝
    assert rows["라운지"]["flag"] == "no_task" and rows["라운지"]["chats"][0]["hwnd"] == 11
    assert any(t.startswith("📝 홈페이지: 라운지") for t in texts)


def test_task_now_is_cleared_only_when_another_chat_matches(monkeypatch):
    saves, signals = [], []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text)))
    url_161 = "https://claude.ai/chat/clip161"
    url_t86 = "https://claude.ai/chat/notion86"
    url_165 = "https://claude.ai/chat/home165"
    b = {
        "tasks": {
            "T86": {"id": "T86", "name": "노션 일기 옮기기", "status": "진행", "worker": "claude-web-161", "text": "노션 일기 옮기기"},
            "T159": {"id": "T159", "name": "받은노트 정리", "status": "진행", "worker": "claude-web-165", "text": "받은노트 정리"},
        },
        "owners": {"T86": ["claude-web-161"], "T159": ["claude-web-165"]},
    }
    fake = SimpleNamespace(
        task_boards={"옵시디언": b},
        cfg={
            "group_checklists": {},
            "chat_history": {
                "sid:161": {
                    url_161: {"title": "PC 클립보드 설정 켜기", "tasks": ["옵시디언:T86"]},
                    url_t86: {"title": "노션 일기를 옵시디언으로 옮기기"},
                },
                "sid:165": {
                    url_165: {"title": "홈페이지 남은 작업"},
                    "https://claude.ai/chat/other": {"title": "다른 작업 이야기"},
                },
            },
        },
        windows={},
        chat_items={},
        sid=lambda key: "sid:161" if "161" in key else "sid:165",
        save=lambda: saves.append(1),
        tag_task_chat=lambda key, url, group, text, title="": cp.Manager.tag_task_chat(fake, key, url, group, text, title),
    )
    cards = [
        {"name": "161", "worker": "claude-web-161", "key": "Profile 161", "hwnd": 11,
         "chat_url": url_161, "chat_title": "PC 클립보드 설정 켜기", "first_title": "", "viewing": ""},
        {"name": "165", "worker": "claude-web-165", "key": "Profile 165", "hwnd": 12,
         "chat_url": url_165, "chat_title": "홈페이지 남은 작업", "first_title": "", "viewing": ""},
    ]
    # 1번째 바퀴: board_card_extras → note_card_tasks
    cp.Manager.board_card_extras(fake, "옵시디언", cards, [])
    cp.Manager.note_card_tasks(fake, "옵시디언", cards)
    assert cards[0]["task_now"] == "" and cards[0]["task_now_label"] == ""
    assert fake.cfg["chat_history"]["sid:161"][url_161]["tasks"] == []
    assert cards[1]["task_now"] == "T159" and cards[1]["task_now_label"] == "T159 받은노트 정리"
    assert len(signals) == 1 and signals[0][0] == 284

    # 2번째 바퀴: 다시 붙이지 않고, 저장·확인 신호도 되풀이되지 않아야 한다
    saves_after_first = len(saves)
    cp.Manager.board_card_extras(fake, "옵시디언", cards, [])
    cp.Manager.note_card_tasks(fake, "옵시디언", cards)
    assert cards[0]["task_now"] == ""
    assert fake.cfg["chat_history"]["sid:161"][url_161]["tasks"] == []
    assert cards[1]["task_now"] == "T159"
    assert len(saves) == saves_after_first
    assert len(signals) == 1


def test_board_error_and_no_board():
    fake = SimpleNamespace(task_boards={"g": {"tasks": {}, "owners": {}, "error": "TASKS.md 를 찾지 못함"}}, cfg={},
                           windows={}, chat_items={})
    assert cp.Manager.board_card_extras(fake, "g", [], []) == {"board_error": "TASKS.md 를 찾지 못함"}
    assert cp.Manager.board_card_extras(fake, "없는 그룹", [], []) == {}
    # 저장소 없이 맡김표만 있는 그룹: 대화만으로 돈다
    fake.cfg = {"group_checklists": {"g2": ["기능 A"]}}
    todo = []
    out = cp.Manager.board_card_extras(fake, "g2", [], todo)
    assert out["checklist"][0]["flag"] == "none" and todo[0]["text"].startswith("❗ g2: 기능 A")


def test_group_repo_path_relative_to_repos_root(tmp_path):
    assert cp.group_repo_path("HomePage") == cp.REPOS_ROOT / "HomePage"
    assert cp.group_repo_path(str(tmp_path)) == tmp_path
    # PC 마다 폴더가 다르면 ';' 후보 — git 저장소가 있는 첫 후보(ISSUE-090)
    a, b = tmp_path / "a", tmp_path / "b"
    (b / ".git").mkdir(parents=True)
    assert cp.group_repo_path(f"{a};{b}") == b
    assert cp.group_repo_path(f"{tmp_path / 'x'};{tmp_path / 'y'}") == tmp_path / "x"   # 어디에도 없으면 첫 후보
    assert tb.read_board(tmp_path)["error"].startswith("git 저장소가 아님")


def test_note_chat_items_remembers_by_url(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "CHAT_ITEMS", tmp_path / "chat_items.json")
    monkeypatch.setattr(cp, "win_title", lambda hwnd: "수행평가 math-3-2-5-perf 수학 - Claude - Chrome")
    fake = SimpleNamespace(
        windows={5: {"key": "Profile 166"}}, profiles={"Profile 166": "166 (a@b)"}, chat_items={}, _dashboard_at=9.0,
        replies={5: {"status": "끝남", "chat": {"messages": [{"who": "Claude", "text": "mor-3-2-6-perf 도 할까요?"}]}}},
        cfg={"group_checklists": {"홈페이지": ["math-3-2-5-perf = 수학 무게", "mor-3-2-6-perf"]}},
        group_of_key=lambda key: "홈페이지", save_chat_items=lambda: cp.Manager.save_chat_items(fake))
    cp.Manager.note_chat_items(fake, 5, "https://claude.ai/chat/x")
    e = fake.chat_items["https://claude.ai/chat/x"]
    assert (e["keys"], e["how"], e["name"], e["group"]) == (["math-3-2-5-perf"], "제목", "166", "홈페이지")
    assert (tmp_path / "chat_items.json").exists() and fake._dashboard_at == 0.0
    assert "mor-3-2-6-perf 도 할까요" not in (tmp_path / "chat_items.json").read_text(encoding="utf-8")   # 대화 글은 저장 안 함
    cp.Manager.note_chat_items(fake, 5, None)   # 대화 창이 아니면 아무것도 안 함
    assert len(fake.chat_items) == 1


def test_pending_assign_shows_waiting_and_offers_assign():
    """맡기기(ISSUE-048): ❗ 줄은 '내가 할 일'에 [맡기기] 정보, 맡기는 중인 창은 ⏳ 로 보이고 ❗ 가 사라진다."""
    fake = SimpleNamespace(task_boards={}, cfg={"group_checklists": {"g": ["기능 A", "기능 B = 비"]}},
                           windows={7: {"key": "Profile 9"}}, chat_items={}, profiles={"Profile 9": "9 (a@b)"},
                           pending_assign={7: {"item": "기능 B", "group": "g", "title": "기능 B 비", "url": "", "sent": False}})
    todo = []
    rows = {r["key"]: r for r in cp.Manager.board_card_extras(fake, "g", [], todo)["checklist"]}
    assert rows["기능 A"]["flag"] == "none" and todo[0]["assign"] == {"group": "g", "item": "기능 A"}
    b = rows["기능 B"]
    assert b["flag"] == "" and b["chats"][0]["hwnd"] == 7 and b["chats"][0]["status"] == "첨부·보내기 기다림"
    assert len(todo) == 1


def _assign_fake(tmp_path, monkeypatch, title):
    monkeypatch.setattr(cp, "CHAT_ITEMS", tmp_path / "chat_items.json")
    monkeypatch.setattr(cp, "win_title", lambda hwnd: title + " - Claude - Chrome")
    monkeypatch.setattr(cp, "page_url", lambda hwnd: "https://claude.ai/chat/new")
    calls = []
    fake = SimpleNamespace(
        windows={5: {"key": "Profile 9", "chat_url": "https://claude.ai/chat/new"}}, profiles={"Profile 9": "9 (a@b)"},
        chat_items={}, _dashboard_at=9.0, replies={5: {"status": "끝남"}}, notes=[],
        tag_task_chat=lambda *_a: False,   # 대역에는 설정이 없다(ISSUE-145)
        pending_assign={5: {"item": "기능 B", "group": "g", "title": "기능 B 비", "sent": True, "until": 9e12,
                            "url": "", "seen": 0.0, "tries": 0, "busy": 0.0}},
        label=lambda h: "9", dashboard_note=lambda h, t, done=True: fake.notes.append(t),
        when_idle=lambda h, fn, **kw: (calls.append(h), fn()),
        rename_chat_from_dashboard=lambda h, t: calls.append(t))
    fake.save_chat_items = lambda: cp.Manager.save_chat_items(fake)
    return fake, calls


def test_check_pending_assign_links_chat_and_renames(tmp_path, monkeypatch):
    fake, calls = _assign_fake(tmp_path, monkeypatch, "새 대화")
    fake.pending_assign[5]["before"] = "https://claude.ai/chat/new"   # 맡기기 전에 보던 대화면 아직 아님
    cp.Manager.check_pending_assign(fake, 5)
    assert not fake.chat_items and not calls
    fake.pending_assign[5]["before"] = "https://claude.ai/chat/old"
    cp.Manager.check_pending_assign(fake, 5)
    e = fake.chat_items["https://claude.ai/chat/new"]
    assert (e["keys"], e["how"], e["group"], e["name"]) == (["기능 B"], "맡기기", "g", "9")
    assert calls == [5, "기능 B 비"] and fake.pending_assign[5]["tries"] == 1 and fake.pending_assign[5]["busy"] == 0.0
    # claude.ai 가 제목을 다시 지어 덮었으면 한 번 더, 그래도 안 되면 그만두고 알림
    fake.pending_assign[5]["tries"] = 2
    cp.Manager.check_pending_assign(fake, 5)
    assert 5 not in fake.pending_assign and "맞추지 못함" in fake.notes[-1]


def test_check_pending_assign_waits_while_answering_and_stops_when_named(tmp_path, monkeypatch):
    fake, calls = _assign_fake(tmp_path, monkeypatch, "기능 B 비")
    fake.replies[5]["status"] = "답하는 중"
    import time as _t
    cp.Manager.check_pending_assign(fake, 5)
    assert calls == [] and fake.pending_assign[5]["url"]   # 첫 답이 나오는 중엔 이름을 안 바꿈
    fake.pending_assign[5].update(tries=1, seen=_t.time() - 400)
    cp.Manager.check_pending_assign(fake, 5)
    assert 5 not in fake.pending_assign   # 바꾼 이름이 3분 넘게 그대로 → 끝


@pytest.mark.parametrize("now", _CLOCK_CASES)
def test_note_chat_items_keeps_assigned_item(tmp_path, monkeypatch, now):
    _freeze_item_links_now(monkeypatch, now)
    monkeypatch.setattr(cp, "CHAT_ITEMS", tmp_path / "chat_items.json")
    monkeypatch.setattr(cp, "win_title", lambda hwnd: "다른 제목 - Claude - Chrome")
    url = "https://claude.ai/chat/y"
    at = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
    fake = SimpleNamespace(
        windows={5: {"key": "Profile 9"}}, profiles={}, _dashboard_at=0.0,
        chat_items={url: {"keys": ["기능 B"], "how": "맡기기", "at": at}},
        replies={5: {"status": "끝남", "chat": {"messages": [{"who": "나", "text": "첨부 봐 줘"}]}}},
        cfg={"group_checklists": {"g": ["기능 B"]}}, group_of_key=lambda key: "g")
    fake.save_chat_items = lambda: cp.Manager.save_chat_items(fake)
    cp.Manager.note_chat_items(fake, 5, url)
    assert fake.chat_items[url]["keys"] == ["기능 B"] and fake.chat_items[url]["how"] == "맡기기"


A = "https://claude.ai/chat/aaaaaaaa-0000-0000-0000-000000000001"
B = "https://claude.ai/chat/bbbbbbbb-0000-0000-0000-000000000002"


def test_recent_chat_list_unread_and_dedupe():
    links = [("수행평가 math-3-2-5-perf 수학 읽지 않은 응답", "claude.ai/chat/aaaaaaaa-0000-0000-0000-000000000001?from=row"),
             ("같은 대화", A), ("프로젝트", "https://claude.ai/project/x"), ("다른 대화 실행 중", B)]
    got = cp.recent_chat_list(links)
    assert got == [{"title": "수행평가 math-3-2-5-perf 수학", "url": A, "unread": True, "running": False},
                   {"title": "다른 대화", "url": B, "unread": False, "running": True}]
    assert len(cp.recent_chat_list([(f"t{i}", f"https://claude.ai/chat/{i:08d}-0000-0000-0000-000000000000") for i in range(9)])) == 5


@pytest.mark.parametrize("now", _CLOCK_CASES)
def test_note_recent_chats_links_items_by_title(tmp_path, monkeypatch, now):
    """대화 이름 기준(ISSUE-049): 목록 제목에 맡김표 항목이 있으면 열어 보지 않은 대화도 맡김표에. 직접 읽은 기록은 안 덮음."""
    _freeze_item_links_now(monkeypatch, now)
    monkeypatch.setattr(cp, "CHAT_ITEMS", tmp_path / "chat_items.json")
    at = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
    fake = SimpleNamespace(recent_chats={}, _dashboard_at=9.0, profiles={"Profile 9": "168 (a@b)"},
                           chat_items={B: {"keys": ["기능 A"], "how": "내 메시지", "at": at}},
                           cfg={"group_checklists": {"g": ["math-3-2-5-perf = 수학 무게", "기능 A"]}},
                           group_of_key=lambda key: "g", sid=lambda key: key, work_chats_records={})
    fake.save_chat_items = lambda: cp.Manager.save_chat_items(fake)
    recents = [{"title": "math-3-2-5-perf 수학 무게", "url": A, "unread": False},
               {"title": "기능 A 말고 다른 것", "url": B, "unread": False}]
    cp.Manager.note_recent_chats(fake, "Profile 9", recents)
    assert fake.recent_chats["Profile 9"] == recents and fake._dashboard_at == 0.0
    e = fake.chat_items[A]
    assert (e["keys"], e["how"], e["name"], e["group"]) == (["math-3-2-5-perf"], "목록 제목", "168", "g")
    assert fake.chat_items[B]["how"] == "내 메시지"   # 직접 읽은 기록이 우선


def test_work_kind_splits_stopped_ask_done():
    """현황판 작업 상태 세 칸(ISSUE-050): 토큰 끝나 멈춤 · 내 답 필요 · 끝남."""
    from datetime import datetime
    now = datetime(2026, 12, 3, 16, 0)
    later = datetime(2026, 12, 3, 18, 30)
    mine = {"messages": [{"who": "나", "text": "이어서 해 줘"}], "streaming": False}
    asked = {"messages": [{"who": "Claude", "text": "A 와 B 중 어느 쪽으로 할까요?"}], "streaming": False}
    done = {"messages": [{"who": "Claude", "text": "다 했습니다."}], "streaming": False}
    wk = cp.work_kind
    assert wk(True, "일시 중지", mine, later, None, now) == ("stopped", "18:30 풀림 · 작업 중 멈춤")
    assert wk(True, "일시 중지", done, later, None, now) == ("stopped", "18:30 풀림 · 멈추기 전 일은 끝남")
    assert wk(False, "", None, later, "interrupted", now) == ("stopped", "18:30 풀림 · 닫을 때 작업 중 멈춤")
    assert wk(False, "", None, None, "interrupted", now) == ("stopped", "풀림 — 열고 이어서 · 닫을 때 작업 중 멈춤")
    assert wk(True, "보낸 뒤 대기", mine, None, None, now, returned=True)[0] == "stopped"
    assert wk(True, "보낸 뒤 대기", mine, None, None, now) == ("run", "보낸 뒤 대기")   # 방금 보낸 것은 진행 중
    assert wk(True, "내 답 필요", asked, None, None, now) == ("ask", "질문으로 끝남")
    assert wk(False, "", None, None, "asking", now) == ("stopped", "풀림 — 열고 이어서 · 닫을 때 질문으로 끝남")   # 소진(ISSUE-052)
    assert wk(True, "끝남", done, None, None, now, returned=True) == ("done", "답이 끝남")
    assert wk(False, "", None, later, "done", now) == ("stopped", "18:30 풀림 · 닫을 때 일은 끝남")
    assert wk(True, "답하는 중", {"messages": [], "streaming": True}, None, None, now)[0] == "run"
    assert wk(True, "메시지 없음", {"messages": [], "streaming": False}, None, None, now)[0] == "idle"
    assert wk(False, "", None, None, None, now) == ("idle", "")


def test_work_kind_stalled_streaming_goes_to_stopped():
    """답하는 중·보낸 뒤 대기인데 화면이 10분 넘게 그대로면 ⏸ 칸(토큰 아님 — 먹통, ISSUE-055)."""
    from datetime import datetime
    now = datetime(2026, 12, 3, 18, 40)
    mine = {"messages": [{"who": "나", "text": "dㅡㅇ"}], "streaming": True}
    assert cp.work_kind(True, "답하는 중", mine, None, None, now, still_min=9) == ("run", "답하는 중")
    kind, note = cp.work_kind(True, "답하는 중", mine, None, None, now, still_min=19)
    assert kind == "stopped" and note.startswith("19분째 그대로 — 토큰 아님")
    assert cp.work_kind(True, "보낸 뒤 대기", {**mine, "streaming": False}, None, None, now, still_min=12)[0] == "stopped"
    assert cp.work_kind(True, "끝남", {"messages": [{"who": "Claude", "text": "다 했습니다."}], "streaming": False},
                        None, None, now, still_min=60) == ("done", "답이 끝남")   # 끝난 창은 오래 그대로여도 그대로


def test_message_age_counts_for_stall_after_two_minutes():
    """켠 직후에도 화면의 마지막 메시지 시각('11시간 전')으로 오래 멈춘 창을 알아봄 — 5분은 직접 지켜본 뒤(ISSUE-058)."""
    assert [cp.ago_minutes(w) for w in ("방금", "30초 전", "5분 전", "11시간 전", "어제", "3일 전", "", None)] == \
           [0, 0, 5, 660, 1440, 4320, None, None]
    chat = {"messages": [{"who": "Claude", "text": "…", "when": "11시간 전"}, {"who": "나", "text": "계속", "when": ""}]}
    assert cp.chat_still_minutes(chat, 4) == 4      # 아직 오래 도는 명령일 수 있음
    assert cp.chat_still_minutes(chat, 5) == 660
    assert cp.chat_still_minutes({"messages": [{"who": "나", "text": "x", "when": "방금"}]}, 3) == 3


def test_stale_page_banner_detected():
    """claude.ai '이 페이지는 최신 버전이 아닙니다 … [새로고침]' 안내(ISSUE-059) — 문구가 있을 때만 새로고침을 누른다."""
    assert cp.is_stale_page("…  이 페이지는 최신 버전이\n아닙니다. 계속하려면 페이지를 새로고침하세요. 새로고침")
    assert cp.is_stale_page("This page is out of date. Refresh")
    assert not cp.is_stale_page("새로고침 해 보세요") and not cp.is_stale_page(None)


def test_board_summary_for_foreman():
    """ISSUE-089: 작업반장용 그룹 작업표 요약 — 상태별 개수, 남은 일은 진행·MR중·막힘·검토·대기 차례, 선생님·완료는 빼고."""
    fake = SimpleNamespace(task_boards={"홈페이지": board(), "투자": {"error": "구글 문서 읽기 실패"}},
                           BOARD_OPEN_HEADS=cp.Manager.BOARD_OPEN_HEADS)
    s = cp.Manager.board_summary(fake, "홈페이지")
    assert s["counts"]["선생님"] == 2 and s["counts"]["막힘"] == 1
    assert [r["id"] for r in s["open"]] == ["T59", "T54"]   # 진행 → 막힘
    assert s["open"][0]["worker"] == "claude-web-163"
    assert cp.Manager.board_summary(fake, "투자")["error"] and cp.Manager.board_summary(fake, "없음") is None


def test_board_task_history_collects_groups_and_errors():
    """ISSUE-119 1단계: task_boards·묶은 대화에서 그룹별 task_history 를 만든다."""
    fake = SimpleNamespace(
        task_boards={"홈페이지": {**board(), "merges": [], "worklog": []}, "투자": {"error": "구글 문서 읽기 실패"}},
        chat_items={"https://claude.ai/chat/aaa": {"keys": ["T53"], "name": "166", "group": "홈페이지"}},
    )
    groups = [
        {"name": "홈페이지", "cards": [{"key": "Profile 163", "name": "163", "worker": "claude-web-163",
                                    "open": True, "hwnd": 21, "tasks": [], "chat_title": ""}]},
        {"name": "투자", "cards": []},
    ]
    res = cp.Manager.board_task_history(fake, groups, {"x": {"group": "홈페이지", "text": "T54 확인", "sid": "acct:170"}})
    assert [g["group"] for g in res] == ["홈페이지", "투자"]
    assert res[1]["error"] == "구글 문서 읽기 실패" and res[1]["rows"] == []
    by_id = {r["id"]: r for r in res[0]["rows"]}
    assert by_id["T59"]["hwnd"] == 21 and by_id["T59"]["open"] is True
    assert "166" in by_id["T53"]["trail"] and "170" in by_id["T54"]["trail"]


def test_read_board_includes_done_file(tmp_path):
    """홈페이지 T183: 끝난 줄을 TASKS_DONE.md 로 옮겨도 그 번호는 '완료' 로 읽히고, 같은 번호면 TASKS.md 가 지금."""
    head = "| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 상태 |\n|---|---|---|---|---|\n"
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "TASKS.md").write_text(head + "| T2 | 나 | `b` | 됨 | 대기 |\n", encoding="utf-8")

    def commit():
        for a in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x"]):
            subprocess.run(["git", "-C", str(tmp_path), *a], check=True, capture_output=True)

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    commit()
    assert set(tb.read_board(tmp_path, fetch=False)["tasks"]) == {"T2"}     # 보관 파일이 없는 저장소는 그대로
    (tmp_path / "docs" / "TASKS_DONE.md").write_text(
        head + "| T1 | 가 | `a` | 됨 | 완료(MR !1) |\n| T2 | 나 | `b` | 됨 | 완료 |\n\n- T3: 옛 기록 | 완료 |\n", encoding="utf-8")
    commit()
    tasks = tb.read_board(tmp_path, fetch=False)["tasks"]
    assert {k: v["status"] for k, v in tasks.items()} == {"T1": "완료(MR !1)", "T2": "대기"}
