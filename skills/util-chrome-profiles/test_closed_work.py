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
