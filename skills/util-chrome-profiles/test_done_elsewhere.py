"""ISSUE-285: 다른 창에서 이미 합친 일은 이어서 하지 않고 끝남 처리."""
import sqlite3
from datetime import datetime, timedelta
from types import SimpleNamespace

import chat_text
import chrome_profiles as cp
import diagnostic_log as diag_log
import done_elsewhere as de
import state_log
from test_chrome_profiles_ui import _make_manager, qapp  # noqa: F401

# 실제 git log origin/main --merges --since="2026-12-27 00:00" --format=%cI%x09%s 에서 옮긴 제목
REAL_MERGES = [
    {"at": "2026-12-28T13:44:54+09:00", "subject": "merge: task/S8-personal-storybook-reader-todo-gear-hold (PR #328, 작성 claude-web-173, 검토 없음(쉬운 일), 합침 claude-web-173)"},
    {"at": "2026-12-28T13:41:55+09:00", "subject": "merge: docs/bundle-neis-panel (PR #327, 작성 claude-web-183, 검토 claude-web-185, 합침 claude-web-185)"},
    {"at": "2026-12-28T13:14:14+09:00", "subject": "merge: task/T278-gear-one-second-hold (PR #325, 작성 claude-web-195, 검토 claude-web-188, 합침 claude-web-188)"},
    {"at": "2026-12-28T11:25:44+09:00", "subject": "merge: task/T272-title-matcher (PR #315, 작성 claude-web-178, claude-web-185, 검토 claude-web-188, 합침 ag-176)"},
    {"at": "2026-12-28T11:20:01+09:00", "subject": "merge: origin/main → task/T272-title-matcher (일지 충돌은 양쪽 줄 유지)"},
    {"at": "2026-12-28T11:18:17+09:00", "subject": "Merge remote-tracking branch 'origin/main' into docs/storybook-pc-naming-note"},
    {"at": "2026-12-28T11:15:04+09:00", "subject": "merge: task/T274-capture-gate (PR #316, 작성 claude-web-185, 검토 claude-web-179, 합침 claude-web-179)"},
    {"at": "2026-12-28T11:01:43+09:00", "subject": "merge: task/T275-review-screen (PR #322, 작성 claude-web-162, 검토 claude-web-188, 합침 claude-web-188)"},
    {"at": "2026-12-28T10:59:17+09:00", "subject": "merge: origin/main → task/T274-capture-gate (일지 충돌은 양쪽 줄 유지)"},
    {"at": "2026-12-28T10:58:39+09:00", "subject": "merge: main into task/T271-sample (resolve worklog conflict)"},
    {"at": "2026-12-28T08:21:07+09:00", "subject": "merge: task/T276-toddler-screen (PR #317, 작성 claude-web-178, 검토 claude-web-은정, 합침 claude-web-은정)"},
    {"at": "2026-12-27T18:52:02+09:00", "subject": "Merge pull request #308 from leechangsu2131/task/S8-teacher-3dprint-note9-button"},
    {"at": "2026-12-27T12:00:00+09:00", "subject": "[antigravity-1] Merge branch 'task/T184-mul-blocks' into 'main' (MR !142)"},
    {"at": "2026-12-27T07:05:42+09:00", "subject": "Merge remote-tracking branch 'origin/task/T266-sheet-splitter' into try/storybook-050"},
]


def test_only_merges_to_main_are_done():
    got = de.merged_at(REAL_MERGES)
    assert got[("PR", "316")] == "2026-12-28T11:15:04+09:00"
    assert got[("T", "T274")] == "2026-12-28T11:15:04+09:00"
    assert got[("PR", "322")] == "2026-12-28T11:01:43+09:00"
    assert got[("T", "T275")] == "2026-12-28T11:01:43+09:00"
    assert got[("PR", "328")] == "2026-12-28T13:44:54+09:00"
    assert got[("PR", "308")] == "2026-12-27T18:52:02+09:00"
    assert got[("MR", "142")] == "2026-12-27T12:00:00+09:00"
    assert got[("T", "T184")] == "2026-12-27T12:00:00+09:00"
    # main 을 가지에 합친 줄·try 가지 합침·S8 접두어는 합쳐진 번호로 잡지 않는다
    assert got[("T", "T272")] == "2026-12-28T11:25:44+09:00"
    assert ("T", "T271") not in got
    assert ("T", "T266") not in got
    assert ("T", "S8") not in got


def test_complete_requires_all_refs_and_aware_vs_naive_time():
    # %cI (+09:00) 와 기록의 closed/at (타임존 없음) 을 함께 견줘도 TypeError 없이 동작해야 한다
    messages = [{"who": "나", "text": "할 일 #316·T275"}]
    assert de.done_after(messages, REAL_MERGES, "2026-12-28T10:54") == [("PR", "316"), ("T", "T275")]
    assert de.done_after(messages, REAL_MERGES, "2026-12-28T10:54:00") == [("PR", "316"), ("T", "T275")]
    assert de.done_after(messages, REAL_MERGES, "2026-12-28T11:16:00") == []
    assert de.done_after(messages, [], "2026-12-28T10:54:00") == []


def test_reported_pr_316_and_t275_real_text_shape():
    messages = [
        {"who": "나", "text": "할 일 #316·T275"},
        {"who": "Claude", "text": "[상태] 하는 일: #316 / 끝낸 것: #310 / 다음: T275 / 막힘: 없음\n참고로 PR #999 도 있습니다."},
    ]
    assert de.remaining_refs(messages) == [("PR", "316"), ("T", "T275")]
    assert de.done_after(messages, REAL_MERGES, "2026-12-28T10:54") == [("PR", "316"), ("T", "T275")]


def test_remaining_refs_uses_last_state_and_skips_done_and_trailing_text():
    messages = [
        {"who": "나", "text": "할 일 #316·T275"},
        {"who": "Claude", "text": "[상태] 하는 일: #310 / 끝낸 것: 없음 / 다음: #311\n중간 설명"},
        {"who": "Claude", "text": "본문 #888\n[상태] 하는 일: #316 / 끝낸 것: #312 T270 / 다음: T275 / 막힘: #322\n상태 뒤 글 #777"},
    ]
    assert de.remaining_refs(messages) == [("PR", "316"), ("T", "T275"), ("PR", "322")]
    # 마지막 상태가 모두 끝낸 것뿐이면 남은 번호 없음(앞의 '나' 글로 되돌아가지 않음)
    finished = [
        {"who": "나", "text": "할 일 #316·T275"},
        {"who": "Claude", "text": "[상태] 하는 일: 없음 / 끝낸 것: #316 · T275 / 다음: 없음 / 막힘: 없음"},
    ]
    assert de.remaining_refs(finished) == []
    # '·' 구분자도 필드별로 나눈다
    dot_sep = [
        {"who": "나", "text": "할 일 #316·T275"},
        {"who": "Claude", "text": "[상태] 끝낸 것: #310 · 하는 일: #316 · 다음: T275"},
    ]
    assert de.remaining_refs(dot_sep) == [("PR", "316"), ("T", "T275")]


def test_format_refs_uses_symbols():
    assert de.format_refs([("PR", "316"), ("MR", "138"), ("T", "T275")]) == "#316·!138·T275"


def test_saved_chat_text_flows_into_remaining_refs(tmp_path):
    path = tmp_path / "chat.sqlite3"
    chat_text.save_batch([{
        "sid": "acct",
        "url": "https://claude.ai/chat/x",
        "title": "계속",
        "messages": [
            {"who": "나", "text": "할 일 #316·T275"},
            {"who": "Claude", "text": "[상태] 다음: T275 계속"},
        ],
    }], path)
    messages = de.read_messages(path, "acct", "https://claude.ai/chat/x")
    assert de.remaining_refs(messages) == [("T", "T275")]


def test_read_messages_logs_diag_without_text_on_error(tmp_path, monkeypatch):
    events = []
    monkeypatch.setattr(diag_log, "record_event", lambda name, **kw: events.append((name, kw)))
    bad = tmp_path / "broken.sqlite3"
    bad.write_text("비밀 대화 본문 not a database", encoding="utf-8")
    assert de.read_messages(bad, "acct", "https://claude.ai/chat/secret") == []
    assert events
    assert "비밀 대화 본문" not in str(events)
    assert "secret" not in str(events)


def _setup_done_manager(tmp_path, monkeypatch, merges=None, messages=None):
    db = tmp_path / "chat.sqlite3"
    chat_text.save_batch([{
        "sid": "acct:a@example.com",
        "url": "https://claude.ai/chat/done162",
        "title": "할 일 #316·T275",
        "messages": messages or [
            {"who": "나", "text": "할 일 #316·T275"},
            {"who": "Claude", "text": "[상태] 하는 일: #316 / 끝낸 것: 없음 / 다음: T275 / 막힘: 없음"},
        ],
    }], db)
    monkeypatch.setattr(chat_text, "DB_PATH", db)
    monkeypatch.setattr(state_log, "state_dir", lambda: tmp_path / "state")
    profiles = lambda browser, _edge: {
        "Profile 1": {"name": "162 (a@example.com)", "folder": "Profile 1", "browser": browser, "sid": "acct:a@example.com"},
    }
    mgr = _make_manager(tmp_path, monkeypatch, profiles=profiles)
    monkeypatch.setattr(mgr, "group_of_key", lambda _k: "홈페이지")
    monkeypatch.setattr(mgr, "group_of", lambda _k: "홈페이지")
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 120)
    mgr.writer_role = True
    mgr.task_boards = {"홈페이지": {"tasks": {}, "merges": list(REAL_MERGES if merges is None else merges)}}
    mgr.cfg["chat_history"] = {"acct:a@example.com": {"https://claude.ai/chat/done162": {"title": "할 일 #316·T275", "status": "중단"}}}
    mgr.cfg["closed_states"] = {
        "acct:a@example.com": {
            "state": "interrupted",
            "at": "2026-12-28T10:54",
            "closed": "2026-12-28T10:54",
            "resume": (datetime.now() - timedelta(minutes=5)).isoformat(timespec="minutes"),
            "title": "할 일 #316·T275",
            "url": "https://claude.ai/chat/done162",
        }
    }
    return mgr, db


def test_handoff_messages_all_four_call_sites_show_refs(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr, _db = _setup_done_manager(tmp_path, monkeypatch)
    try:
        logs, dialogs, signals = [], [], []
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
        monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kw: signals.append((issue, text)))
        monkeypatch.setattr(cp.QMessageBox, "question", lambda _s, _t, text, **kw: dialogs.append(text) or cp.QMessageBox.StandardButton.Yes)
        monkeypatch.setattr(mgr, "statusBar", lambda: SimpleNamespace(showMessage=lambda *_a: None))

        # 1) resume_spent (confirm=True, handed only)
        assert mgr.resume_spent(confirm=True) == 0
        assert "#316·T275 다른 창이 끝냄" in dialogs[0]
        assert "이어받음" not in dialogs[0]
        assert "PR316" not in dialogs[0] and "TT275" not in dialogs[0]
        assert any(t == "손뗌 (ISSUE-161)" and "#316·T275 다른 창이 끝냄" in lines[0] for t, lines in logs)
        assert mgr.cfg["closed_states"]["acct:a@example.com"]["state"] == "done"
        assert mgr.cfg["closed_states"]["acct:a@example.com"]["opened"]
        assert mgr.cfg["chat_history"]["acct:a@example.com"]["https://claude.ai/chat/done162"]["status"] == "끝남"

        # 2) resume_spent (confirm=True, with another active row -> confirmation dialog summary)
        mgr.cfg["closed_states"]["acct:a@example.com"].pop("opened", None)
        mgr.cfg["closed_states"]["acct:a@example.com"]["state"] = "interrupted"
        mgr.cfg["closed_states"]["acct:b@example.com"] = {
            "state": "interrupted",
            "at": "2026-12-28T10:54",
            "resume": (datetime.now() - timedelta(minutes=5)).isoformat(timespec="minutes"),
            "title": "다른 일",
            "url": "https://claude.ai/chat/other",
        }
        mgr.profile_info["Profile 2"] = {"name": "163 (b@example.com)", "folder": "Profile 2", "browser": mgr.profile_info["Profile 1"]["browser"], "sid": "acct:b@example.com"}
        dialogs.clear()
        logs.clear()
        monkeypatch.setattr(mgr, "resume_accounts", lambda *_a, **_kw: None)
        monkeypatch.setattr(mgr, "update_pause_summary", lambda *_: None)
        assert mgr.resume_spent(confirm=True) == 1
        assert "162 (#316·T275 다른 창이 끝냄)" in dialogs[0]
        assert any(t == "손뗌 (ISSUE-161)" and "#316·T275 다른 창이 끝냄" in lines[0] for t, lines in logs)

        # 3) resume_spent (confirm=False, with another active row -> status/log)
        mgr.cfg["closed_states"]["acct:a@example.com"].pop("opened", None)
        mgr.cfg["closed_states"]["acct:a@example.com"]["state"] = "interrupted"
        mgr.cfg["closed_states"]["acct:b@example.com"].pop("opened", None)
        logs.clear()
        signals.clear()
        assert mgr.resume_spent(confirm=False) == 1
        assert any(t == "손뗌 (ISSUE-161)" and "#316·T275 다른 창이 끝냄" in lines[0] for t, lines in logs)
        assert any(issue == 161 and "#316·T275 다른 창이 끝냄" in text for issue, text in signals)

        # 4) _run_auto_resume (mark_close_record_opened 뒤에 closed_state 가 None 이어도 번호가 남아야 한다)
        mgr.cfg["closed_states"].pop("acct:b@example.com", None)
        mgr.cfg["closed_states"]["acct:a@example.com"].pop("opened", None)
        mgr.cfg["closed_states"]["acct:a@example.com"]["state"] = "interrupted"
        logs.clear()
        assert mgr._run_auto_resume(datetime.now().timestamp()) == 0
        assert any(t == "손뗌 (ISSUE-187)" and "#316·T275 다른 창이 끝냄" in lines[0] for t, lines in logs)
    finally:
        mgr.close()


def test_single_account_resume_is_not_blocked_when_done_elsewhere(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr, _db = _setup_done_manager(tmp_path, monkeypatch)
    try:
        resumed = []
        monkeypatch.setattr(mgr, "resume_accounts", lambda items, **kw: resumed.extend(items))
        monkeypatch.setattr(mgr, "update_pause_summary", lambda *_: None)
        # 화면 숫자를 세거나 물음에서 '아니요'를 눌러도 기록은 그대로 — 바뀌면 콕 집은 이어서가 새 대화로 열린다
        mgr.cfg["work_status"] = {"acct:z@example.com": {}}
        mgr.spent_count()
        monkeypatch.setattr(cp.QMessageBox, "question", lambda *_a, **_kw: cp.QMessageBox.StandardButton.No)
        assert mgr.resume_spent(confirm=True) == 0
        assert mgr.cfg["closed_states"]["acct:a@example.com"]["state"] == "interrupted"
        assert mgr.cfg["chat_history"]["acct:a@example.com"]["https://claude.ai/chat/done162"]["status"] == "중단"
        assert mgr.resume_spent(confirm=False, only={"Profile 1"}) == 1
        assert resumed == [("Profile 1", "https://claude.ai/chat/done162")]
        assert mgr.cfg["closed_states"]["acct:a@example.com"]["state"] == "interrupted"
        assert not mgr.cfg["closed_states"]["acct:a@example.com"].get("opened")
    finally:
        mgr.close()


def test_partial_merge_note_matches_send_check_and_watch(qapp, tmp_path, monkeypatch):  # noqa: F811
    # #316 만 합쳐지고 T275 는 아직 안 합쳐짐
    partial = [m for m in REAL_MERGES if "T275" not in m["subject"]]
    mgr, _db = _setup_done_manager(tmp_path, monkeypatch, merges=partial)
    try:
        mgr.windows = {77: {"key": "Profile 1", "folder": "Profile 1", "chat_url": "https://claude.ai/chat/done162"}}
        mgr.replies = {77: {"status": "끝남", "chat": {"messages": [{"who": "나", "text": "할 일 #316·T275"}]}}}
        expected_note = " (그 사이 #316 은 다른 창이 합쳤습니다. 남은 것만 이어서 해 주세요.)"
        expected_full = "다음" + expected_note
        sent, watched = [], []
        monkeypatch.setattr(cp, "page_url", lambda _h: "https://claude.ai/chat/done162")
        monkeypatch.setattr(cp, "dismiss_popups", lambda _h: None)
        monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
        monkeypatch.setattr(cp, "auto_click_once", lambda *_a, **_kw: None)
        monkeypatch.setattr(cp, "find_input", lambda _h: (object(), "input"))
        monkeypatch.setattr(cp, "get_clipboard", lambda: None)
        monkeypatch.setattr(cp.off_ui, "run", lambda fn: fn())
        monkeypatch.setattr(cp, "send_text", lambda h, c, text: sent.append(text) or True)
        monkeypatch.setattr(cp, "automation_log", lambda *_a, **_kw: None)
        monkeypatch.setattr(mgr, "notify", lambda *_a, **_kw: None)
        monkeypatch.setattr(mgr, "note_watch_result", lambda *_a, **_kw: None)
        monkeypatch.setattr(mgr, "spent_handled", lambda _h: None)
        monkeypatch.setattr(mgr, "clear_manual_continue", lambda _h: None)
        monkeypatch.setattr(mgr, "_check_resume_reply_watch", lambda: None)
        monkeypatch.setattr(mgr, "_watch_resume_reply",
                            lambda _k, _h, _l, _b, text, **_kw: watched.append(text))
        mgr._run_resume_typing({"key": "Profile 1", "hwnd": 77, "label": "162", "before_count": 1})
        assert sent == [expected_full]
        assert watched == [expected_full]
        assert "PR316" not in sent[0]
    finally:
        mgr.close()


def test_done_elsewhere_refs_caches_by_url_and_merges(qapp, tmp_path, monkeypatch):  # noqa: F811
    mgr, _db = _setup_done_manager(tmp_path, monkeypatch)
    try:
        calls = []
        orig = de.read_messages

        def spy(path, sid, url):
            calls.append((sid, url))
            return orig(path, sid, url)

        monkeypatch.setattr(de, "read_messages", spy)
        rec = mgr.cfg["closed_states"]["acct:a@example.com"]
        assert mgr._done_elsewhere_refs("Profile 1", rec, "홈페이지") == [("PR", "316"), ("T", "T275")]
        assert mgr._done_elsewhere_refs("Profile 1", rec, "홈페이지") == [("PR", "316"), ("T", "T275")]
        assert len(calls) == 1
        # 합친 목록이 바뀌면 다시 읽는다
        mgr.task_boards["홈페이지"]["merges"] = []
        assert mgr._done_elsewhere_refs("Profile 1", rec, "홈페이지") == []
        assert len(calls) == 2
    finally:
        mgr.close()
