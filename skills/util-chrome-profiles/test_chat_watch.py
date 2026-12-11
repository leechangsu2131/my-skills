"""ISSUE-067: 계정별 대화 기록·북마크·자동감시."""
from datetime import datetime, timedelta

import chat_watch as cw

U1 = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
U2 = "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"


def test_note_chats_refreshes_seen_every_30_minutes_and_keeps_project():
    h, t0 = {}, datetime(2026, 12, 4, 10, 0)
    assert cw.note_chats(h, "s", [{"url": U1, "title": "가"}], "투자", now=t0)
    rec = h["s"][U1]
    assert rec["project"] == "투자" and rec["first"] == rec["seen"] == "2026-12-04T10:00"
    assert not cw.note_chats(h, "s", [{"url": U1, "title": "가"}], now=t0 + timedelta(minutes=10))   # 30분 안 — 그대로
    assert cw.note_chats(h, "s", [{"url": U1, "title": "가", "status": "끝남"}], now=t0 + timedelta(minutes=40))
    assert h["s"][U1]["seen"] == "2026-12-04T10:40" and h["s"][U1]["project"] == "투자" and h["s"][U1]["status"] == "끝남"


def test_history_capped():
    h, t0 = {}, datetime(2026, 12, 4, 10, 0)
    for i in range(cw.HISTORY_MAX + 5):
        cw.note_chats(h, "s", [{"url": f"https://claude.ai/chat/{i:08d}", "title": str(i)}], now=t0 + timedelta(minutes=i))
    assert len(h["s"]) == cw.HISTORY_MAX and "https://claude.ai/chat/00000000" not in h["s"]


def test_bookmark_toggle_and_menu_tree():
    lists = []
    assert cw.toggle_bookmark(lists, U1, "가", "투자") and lists[0]["name"] == cw.BOOKMARK_LIST
    assert cw.bookmarks(lists) == [{"title": "가", "url": U1, "project": "투자"}]
    h = {U1: {"title": "가", "project": "투자", "seen": "2026-12-04T10:00"}, U2: {"title": "나", "project": "", "seen": "2026-12-04T11:00"}}
    m = cw.menu_tree(h, ["깃허브", "투자"], cw.bookmarks(lists), watched_url=U2)
    assert [p["name"] for p in m["projects"]] == ["깃허브", "투자"] and m["projects"][1]["chats"][0]["marked"]
    assert m["other"][0]["title"] == "나" and m["other"][0]["watched"] and m["history"][0]["url"] == U2
    assert not cw.toggle_bookmark(lists, U1, "가") and cw.bookmarks(lists) == []


def test_watch_due():
    lift, now = datetime(2026, 12, 4, 23, 0), datetime(2026, 12, 4, 23, 1)
    assert not cw.watch_due(None, "", now)
    assert not cw.watch_due(lift, "", now)                           # 2분 안 됨
    assert cw.watch_due(lift, "", now + timedelta(minutes=1))
    assert not cw.watch_due(lift, "2026-12-04T23:00", now + timedelta(minutes=5))   # 이 풀림엔 이미 함
    assert "23:02 이어서 예정" in cw.watch_wait_note(lift)


def test_search_chats_across_accounts():
    """ISSUE-074: 모든 계정에서 제목·프로젝트로 찾기, 낱말 모두, 띄어쓰기 무시, 최근 본 순, 목록 항목도."""
    h = {"acct:a": {U1: {"title": "학기말 성적 처리", "project": "업무", "seen": "2026-12-04T10:00"}},
         "acct:b": {U2: {"title": "투자 시트 정리", "project": "투자", "seen": "2026-12-05T09:00"}}}
    lists = {"acct:b": [{"name": "⭐ 북마크", "items": [{"title": "투자 시트 정리", "url": U2},
                                                     {"title": "성적 이름만 적은 대화"}]}]}
    found = cw.search_chats(h, "학기말성적", lists)
    assert [(r["sid"], r["url"]) for r in found] == [("acct:a", U1)]
    assert [r["sid"] for r in cw.search_chats(h, "성적", lists)] == ["acct:a", "acct:b"]
    assert cw.search_chats(h, "투자 정리", lists)[0]["list"] == "⭐ 북마크"   # 기록과 목록이 한 줄로
    assert [r["sid"] for r in cw.search_chats(h, "", lists)][:2] == ["acct:b", "acct:a"]   # 최근 본 순
    assert cw.search_chats(h, "업무 투자", lists) == []
    assert cw.search_chats(None, "x", None) == []


def test_work_project_prefers_group_project_only_if_account_has_it():
    """ISSUE-095: 그룹 이름(메모)이 그 계정 프로젝트에 없으면 그 계정이 일하던 프로젝트로."""
    acc = {U1: {"project": "깃랩 볼트 수정", "seen": "2026-12-12T06:00"},
           U2: {"project": "옛 프로젝트", "seen": "2026-12-01T06:00"}}
    assert cw.work_project(acc, U1, "메모", ["깃랩 볼트 수정"]) == "깃랩 볼트 수정"
    assert cw.work_project(acc, U2, "메모", []) == "옛 프로젝트"                       # 마지막 대화가 먼저
    assert cw.work_project(acc, None, "메모", []) == "깃랩 볼트 수정"                   # 없으면 최근 본 대화
    assert cw.work_project(acc, U1, "메모", ["메모 정리", "깃랩 볼트 수정"]) == "메모"    # 계정에 있으면 그룹 이름
    assert cw.work_project({U1: {"project": "열린 프로젝트"}}, U1, "메모", []) == "메모"  # 모르면 그대로
    assert cw.work_project(None, None, "", []) == ""
