import pytest
from closed_work import assigned_work, handed_off_assignment, is_closed, mark, matches, merge, record_key, task_ref
import chrome_profiles as cp
import done_elsewhere
from test_chrome_profiles_ui import _make_manager, qapp  # noqa: F401


ASSIGNS = {
    "182": "투자 T40-1나, 옛 회사들이 성숙기에 몇 해 머물렀는지 세는 일을 맡아 주세요. …",
    "171": "투자 T40-1나, 옛 회사들이 … 세는 일을 이어받아 주세요. … 앞 작업자(182)가 회사 셋을 마치고 사용량이 떨어졌어요. …",
    "1427": "투자 T40-1가, 옛 회사들이 … 이어받아 주세요. … 앞 작업자 둘(169, 181)이 …",
}


def test_task_ref_keeps_branch_and_ignores_korean_particles():
    assert task_ref("T40-1가,") == ("T40-1", "가")
    assert task_ref("T40-1나") == ("T40-1", "나")
    assert task_ref("T40-1은") == ("T40-1", None)
    assert task_ref("T40-1가요") is None
    assert matches("T40-1", "T40-1가")
    assert matches("T40-1", "T40-1나")
    assert matches("T40-1가", "T40-1가")
    assert not matches("T40-1가", "T40-1나")
    assert not matches("T40", "T40-1가")


def test_mark_new_assignment_undo_merge_and_unread():
    a, b = {}, {}
    sid, url = "sid", "https://claude.ai/chat/x"
    mark(a, sid, url, "T40-1가", ASSIGNS["1427"], "2026-12-29T03:00:00", "총괄 완료")
    assert is_closed(a, sid, url, ASSIGNS["1427"], "T40-1가")
    assert is_closed(a, sid, url, None, None)  # 글을 못 읽으면 닫힌 채 유지
    assert not is_closed(a, sid, url, ASSIGNS["171"], "T40-1나")  # 새 맡김 글이 열어 줌
    mark(b, sid, url, "T40-1가", ASSIGNS["1427"], "2026-12-29T04:00:00", "다른 PC")
    assert merge(a, b)[record_key(sid, url)]["mark"].endswith("04:00:00")
    a[record_key(sid, url)] = {**a[record_key(sid, url)], "active": False}
    assert not is_closed(a, sid, url, ASSIGNS["1427"], "T40-1가")
    assert assigned_work([{"who": "나", "text": "확인 끝났습니다. T40-1가 받아서 쓰고 있습니다. 더 이어서 할 것은 없습니다."}]) == []


def test_real_assignment_texts_only_same_branch_handoff_with_known_later_time():
    own = assigned_work([{"who": "나", "text": ASSIGNS["182"], "at": "2026-12-28T18:50:00"}])[-1]
    h171 = assigned_work([{"who": "나", "text": ASSIGNS["171"], "at": "2026-12-28T18:54:00"}])[-1]
    h1427 = assigned_work([{"who": "나", "text": ASSIGNS["1427"], "at": "2026-12-28T18:59:00"}])[-1]
    h171["who"] = "171"
    h1427["who"] = "1427"
    assert handed_off_assignment(own, [h171]) == "171"
    assert handed_off_assignment(own, [h1427]) == ""
    h171["at"] = None
    assert handed_off_assignment(own, [h171]) == ""
    h171["number"] = "T40-7"
    h171["at"] = own["at"] + 10
    assert handed_off_assignment(own, [h171]) == ""


def test_manager_work_done_dry_run_close_undo_and_answering_skip(tmp_path, monkeypatch, qapp):
    profiles = lambda browser, _edge: {
        f"Profile {i}": {"name": f"{n} (acct:{n}@example.com)", "folder": f"Profile {i}",
                         "browser": browser, "sid": f"acct:{n}@example.com"}
        for i, n in enumerate(("1427", "171", "172"), 1)
    }
    mgr = _make_manager(tmp_path, monkeypatch, profiles=profiles)
    try:
        mgr.cfg["groups"] = [{"name": "투자", "profiles": ["Profile 1", "Profile 2", "Profile 3"]}]
        urls = {"acct:1427@example.com": ["u1427"], "acct:171@example.com": ["u171"], "acct:172@example.com": ["u172"]}
        bodies = {"acct:1427@example.com": ASSIGNS["1427"], "acct:171@example.com": ASSIGNS["171"],
                  "acct:172@example.com": "투자 T39-14, 맡아 주세요."}
        monkeypatch.setattr(done_elsewhere, "read_urls", lambda _p, sid: urls.get(sid, []))
        monkeypatch.setattr(done_elsewhere, "read_messages", lambda _p, sid, _u: [
            {"who": "나", "text": bodies[sid], "at": "2026-12-28T18:59:00"}])
        monkeypatch.setattr(mgr, "save", lambda: None)
        notes = []
        monkeypatch.setattr(mgr, "dashboard_note", lambda _h, text, **_kw: notes.append(text))
        req = {"group": "투자", "number": "T40-1가", "only": "1427", "dry_run": True}
        mgr._dashboard_work_done(req)
        assert ("미리보기 1개" in notes[-1] and "171: 지금은 다른 일(T40-1나)" in notes[-1]
                and "172: 지금은 다른 일(T39-14)" in notes[-1])
        assert not mgr.cfg.get("work_closed")
        req.pop("dry_run")
        mgr._dashboard_work_done(req)
        row = mgr.cfg["work_closed"][record_key("acct:1427@example.com", "u1427")]
        assert row["number"] == "T40-1가"
        req["undo"] = True
        mgr._dashboard_work_done(req)
        assert mgr.cfg["work_closed"][record_key("acct:1427@example.com", "u1427")]["active"] is False
        mgr.windows[999] = {"key": "Profile 1"}
        mgr.replies[999] = {"status": "답하는 중"}
        req.pop("undo")
        mgr._dashboard_work_done(req)
        assert "답하는 중" in notes[-1]
    finally:
        mgr.close()
import sqlite3
import time



def test_real_sqlite_closed_work_reopens_on_new_unlabelled_message(tmp_path, monkeypatch, qapp):
    import chat_text

    db = tmp_path / "chat_text.sqlite3"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE messages(id INTEGER PRIMARY KEY,sid TEXT,url TEXT,who TEXT,text TEXT,norm TEXT,ident TEXT,prefix TEXT,has_full INTEGER,when_text TEXT,seen TEXT,created_at TEXT)")
        conn.executemany("INSERT INTO messages(id,sid,url,who,text,norm,ident,prefix,seen,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)", [
            (1,"acct:1427@example.com","u","나",ASSIGNS["1427"],"old","old","old","2026-12-28 08:00","2026-12-28T08:00:00"),
            (2,"acct:1427@example.com","u","나","다음 12월 29일 오전 8:41","continue","continue","continue","2026-12-29 08:41","2026-12-29T08:41:00"),
        ])
    monkeypatch.setattr(chat_text, "DB_PATH", db)
    monkeypatch.setattr(done_elsewhere, "DB_PATH", db, raising=False)
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        sid = mgr.sid("Profile 1")
        with sqlite3.connect(db) as conn:
            conn.execute("UPDATE messages SET sid=?", (sid,))
        row = {}
        mark(row, sid, "u", "T40-1가", assigned_work(done_elsewhere.read_messages(db,sid,"u"))[-1]["prefix"], "2026-12-29T08:42:00", "총괄")
        mgr.cfg["work_closed"] = row
        assert mgr._closed_work_handoff("Profile 1", "u") == "총괄이 끝냄"
        with sqlite3.connect(db) as conn:
            conn.execute("INSERT INTO messages(id,sid,url,who,text,norm,ident,prefix,seen,created_at) VALUES(3,?,?,?,?,?,?,?,?,?)",
                         (sid,"u","나","삼성전자 배당 표로 정리해줘","new","new","new","2026-12-29 08:43","2026-12-29T08:43:00"))
        assert mgr._closed_work_handoff("Profile 1", "u") == ""
    finally:
        mgr.close()


def test_assignment_latest_work_skips_continue_and_closure_and_normalizes_folded_clock():
    messages = [
        {"who":"나","text":"홈페이지 T118 시험 재전송을 고쳐 주세요.","prefix":"same","norm":"same메시지접힘오후6:54","at":"2026-12-29T08:40:00"},
        {"who":"나","text":"홈페이지 T118 시험 재전송을 고쳐 주세요.","prefix":"same","norm":"same메시지접힘12월28일오후6:54","at":"2026-12-29T08:40:01"},
        {"who":"나","text":"다음 12월 29일 오전 8:41","at":"2026-12-29T08:41:00"},
        {"who":"나","text":"확인 끝났습니다. 더 이어서 할 것은 없습니다.","at":"2026-12-29T08:42:00"},
    ]
    rows = assigned_work(messages)
    assert len(rows) == 1 and rows[0]["number"] == "T118"
    assert rows[0]["prefix"] == "same"


@pytest.mark.parametrize("body", [
    "홈페이지 T118 시험 재전송을 고쳐 주세요.",
    "투자 T41 검토해 줘",
    "삼성전자 배당 표로 정리해줘",
])
def test_assignment_uses_latest_non_continue_message_even_without_assignment_words(body):
    rows = assigned_work([
        {"who":"나", "text":"투자 T40-1가 맡아 주세요.", "prefix":"old", "at":"2026-12-29T08:40:00"},
        {"who":"나", "text":"계속 12월 29일 오전 8:41 (그 사이 171 은 다른 창이 합쳤습니다. T40-1가 완료)", "at":"2026-12-29T08:41:00"},
        {"who":"나", "text":body, "prefix":"new", "at":"2026-12-29T08:42:00"},
    ])
    assert len(rows) == 1
    assert rows[0]["prefix"] == "new"
    assert rows[0]["number"] == ("T118" if "T118" in body else "T41" if "T41" in body else "T40-1가")


def test_assignment_skips_custom_group_continue_word_and_only_closure_pair():
    rows = assigned_work([
        {"who":"나", "text":"투자 T40-1나 맡아 주세요.", "prefix":"old"},
        {"who":"나", "text":"이어가 12월 29일 오전 8:41", "prefix":"continue"},
        {"who":"나", "text":"확인 끝났습니다. T199 마침", "prefix":"work"},
    ], continue_words=["이어가"])
    assert len(rows) == 1 and rows[0]["number"] == "T199" and rows[0]["prefix"] == "work"


def test_handoff_reason_preserves_reason_kind(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr._handoff_reason("총괄이 끝냄") == "총괄이 끝냄"
        assert mgr._handoff_reason("171 이 이어받음") == "171 이 이어받음"
        assert mgr._handoff_reason("171") == "171 이 이어받음"
    finally:
        mgr.close()


def test_work_done_ui_dispatch_does_not_wait_for_database(tmp_path, monkeypatch, qapp):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.cfg["groups"] = [{"name": "투자", "profiles": ["Profile 1"]}]
        notes = []
        monkeypatch.setattr(mgr, "dashboard_note", lambda _h, text, **_kw: notes.append(text))
        monkeypatch.setattr(done_elsewhere, "read_urls", lambda *_a: (time.sleep(.25) or []))
        started = time.perf_counter()
        mgr._dashboard_work_done_async({"group":"투자","number":"T40-1"})
        elapsed = (time.perf_counter() - started) * 1000
        assert elapsed < 100
        deadline = time.perf_counter() + 2
        while not notes and time.perf_counter() < deadline:
            qapp.processEvents()
            time.sleep(.01)
        assert notes and "맡긴 글 못 읽음" not in notes[-1]
    finally:
        mgr.close()


def test_assignment_handoff_scans_database_off_ui_thread(tmp_path, monkeypatch, qapp):
    import chat_text

    db = tmp_path / "chat_text.sqlite3"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE messages(id INTEGER PRIMARY KEY,sid TEXT,url TEXT,who TEXT,text TEXT,norm TEXT,ident TEXT,prefix TEXT,has_full INTEGER,when_text TEXT,seen TEXT,created_at TEXT)")
    monkeypatch.setattr(chat_text, "DB_PATH", db)
    monkeypatch.setattr(done_elsewhere, "read_messages", lambda *_: (time.sleep(.25) or []))
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        record = {"top":{"url":"https://claude.ai/chat/current"}}
        started = time.perf_counter()
        assert mgr._assignment_handoff("Profile 1", record, "투자") == (False, "")
        elapsed = (time.perf_counter() - started) * 1000
        assert elapsed < 100
        monkeypatch.setattr(mgr, "group_of_key", lambda _key: "투자")
        monkeypatch.setattr(mgr, "_assignment_handoff", lambda *_a: (None, ""))
        monkeypatch.setattr(mgr, "spent_targets", lambda *_a: [("Profile 1", "u", {**record, "state":"interrupted", "at":"2026-12-29T08:00:00"})])
        monkeypatch.setattr(mgr, "spent_open_targets", lambda *_a: [])
        monkeypatch.setattr(mgr, "resume_accounts", lambda *_a, **_kw: pytest.fail("판정 중인 일을 이어서는 안 됨"))
        assert mgr.resume_spent(confirm=False, auto=True) == 0
        deadline = time.perf_counter() + 2
        while mgr.__dict__.get("_assignment_handoff_jobs") and time.perf_counter() < deadline:
            qapp.processEvents()
            time.sleep(.01)
        assert not mgr.__dict__.get("_assignment_handoff_jobs")
    finally:
        mgr.close()


def test_real_sqlite_work_done_finds_other_group_accounts_by_group_and_number(tmp_path, monkeypatch, qapp):
    import chat_text

    db = tmp_path / "chat_text.sqlite3"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE messages(id INTEGER PRIMARY KEY,sid TEXT,url TEXT,who TEXT,text TEXT,norm TEXT,ident TEXT,prefix TEXT,has_full INTEGER,when_text TEXT,seen TEXT,created_at TEXT)")
        for ident in ("191", "193"):
            conn.execute("INSERT INTO messages(id,sid,url,who,text,norm,ident,prefix,seen,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                         (int(ident),f"acct:{ident}@example.com",f"u{ident}","나","투자 T40-1, 맡아 주세요.","투자T40-1","투자T40-1","투자T40-1","2026-12-29 08:40", "2026-12-29T08:40:00"))
    monkeypatch.setattr(chat_text, "DB_PATH", db)
    profiles = lambda browser, _edge: {
        f"Profile {i}": {"name": f"{n} (acct:{n}@example.com)", "folder": f"Profile {i}",
                          "browser": browser, "sid": f"acct:{n}@example.com"}
        for i, n in enumerate(("193", "191"), 1)
    }
    mgr = _make_manager(tmp_path, monkeypatch, profiles=profiles)
    try:
        mgr.cfg["groups"] = [{"name":"투자", "profiles":["Profile 1"]}, {"name":"검사", "profiles":["Profile 2"]}]
        monkeypatch.setattr(mgr, "save", lambda: None)
        notes = []
        monkeypatch.setattr(mgr, "dashboard_note", lambda _h, text, **_kw: notes.append(text))
        mgr._dashboard_work_done({"group":"투자", "number":"T40-1"})
        assert set(row["sid"] for row in mgr.cfg["work_closed"].values()) == {"acct:191@example.com", "acct:193@example.com"}, notes
        assert all(row["number"] == "T40-1" for row in mgr.cfg["work_closed"].values())
    finally:
        mgr.close()
