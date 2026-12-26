import json
import re
import sqlite3
import subprocess
import sys
import threading
from datetime import datetime
import time
import zipfile
from pathlib import Path

import pytest

import chat_import
import chat_text


def export_chat(uuid="old-1", messages=None, **extra):
    return {"uuid": uuid, "name": "Invented title", "created_at": "2020-01-01T00:00:00Z",
            "updated_at": "2020-01-03T00:00:00Z", "chat_messages": messages or [
                {"uuid": "m1", "sender": "human", "text": "first question", "created_at": "2020-01-01T10:00:00Z"},
                {"uuid": "m2", "sender": "assistant", "text": "", "content": [{"type": "text", "text": "**old answer**"}], "created_at": "2020-01-01T10:01:00Z"},
                {"sender": "assistant", "content": [{"type": "tool_use", "name": "search"}], "created_at": "2020-01-01T10:02:00Z"},
            ], **extra}


def make_zip(path, conversations, email="teacher@example.test", renamed=False):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("deep/folder/data-export-7.json" if renamed else "deep/folder/conversations.json", json.dumps(conversations))
        if email:
            z.writestr("deep/user-identity-7.json" if renamed else "users.json", json.dumps({"email_address": email}))


def test_import_shapes_duplicate_replace_timestamp_and_search(tmp_path):
    db = tmp_path / "chat.sqlite3"
    source = tmp_path / "export.zip"
    make_zip(source, [export_chat()])
    assert chat_import.import_file(source, db)["messages"] == 2
    assert chat_import.import_file(source, db)["messages"] == 2
    stats = chat_text.stats(db)
    assert stats["chats"] == 1 and stats["messages"] == 2 and stats["imported_accounts"] == 1
    rows = chat_text.search("OLD ANSWER", db)
    assert len(rows) == 1 and rows[0]["url"].endswith("old-1")
    with sqlite3.connect(db) as conn:
        assert {r[0] for r in conn.execute("select who from messages")} == {"나", "Claude"}
    assert rows[0]["when"] == ""
    with sqlite3.connect(db) as conn:
        times = [r[0] for r in conn.execute("select created_at from messages order by id")]
    assert times == ["2020-01-01T19:00:00+09:00", "2020-01-01T19:01:00+09:00"]


def test_stage_two_database_gets_new_columns_without_losing_rows(tmp_path):
    db = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(db) as conn:
        conn.executescript("CREATE TABLE messages(id INTEGER PRIMARY KEY,sid TEXT,url TEXT,who TEXT,text TEXT,norm TEXT,ident TEXT,prefix TEXT,has_full INTEGER,when_text TEXT,seen TEXT); CREATE TABLE chats(sid TEXT,url TEXT,title TEXT,seen TEXT,PRIMARY KEY(sid,url)); CREATE TABLE metadata(name TEXT PRIMARY KEY,value TEXT); INSERT INTO chats VALUES('acct:old@example.test','https://claude.ai/chat/legacy','Saved title','2026-12-26'); INSERT INTO messages VALUES(1,'acct:old@example.test','https://claude.ai/chat/legacy','Claude','legacyword','legacyword','legacyword','legacyword',0,'','2026-12-26'); INSERT INTO metadata VALUES('first_day','2026-12-26');")
    assert chat_text.search("legacyword", db)[0]["title"] == "Saved title"
    assert chat_text.stats(db)["imported_accounts"] == 0


def test_different_names_split_archives_and_content_fallback(tmp_path):
    db = tmp_path / "chat.sqlite3"
    first, second = tmp_path / "a.zip", tmp_path / "b.zip"
    make_zip(first, [export_chat("a", [{"sender": "human", "text": "one", "created_at": "2020-01-01T00:00:00Z"}])], renamed=True)
    make_zip(second, [{"id": "b", "title": "Second", "updatedAt": "2020-01-03T00:00:00Z",
                       "messages": [{"role": "assistant", "text": "", "content": [{"type": "text", "text": "second only"}], "timestamp": "2020-01-02T00:00:00Z"}]}])
    assert chat_import.import_file(first, db)["chats"] == 1
    assert chat_import.import_file(second, db)["chats"] == 1
    assert chat_text.stats(db)["messages"] == 2
    assert len(chat_text.search("secondonly", db)) == 1


@pytest.mark.parametrize("known,expected", [
    ([], "acct:teacher@example.test"),
    (["edge:acct:teacher@example.test"], "edge:acct:teacher@example.test"),
])
def test_email_account_resolution(tmp_path, known, expected):
    db = tmp_path / "chat.sqlite3"
    chat_import.import_file(Path(tmp_path / "unused"), db) if False else None
    if known:
        # A prior message associates the UUID with an Edge account.
        chat_text.save_batch([{"sid": known[0], "url": "https://claude.ai/chat/known", "title": "old",
                               "messages": [{"who": "나", "text": "screen"}]}], db)
        source = tmp_path / "export.zip"
        make_zip(source, [export_chat("known")])
    else:
        source = tmp_path / "export.zip"
        make_zip(source, [export_chat()])
    assert chat_import.import_file(source, db)["sid"] == expected


def test_email_can_resolve_an_edge_profile_and_newer_screen_message_wins(tmp_path):
    db, source = tmp_path / "db.sqlite3", tmp_path / "export.zip"
    make_zip(source, [export_chat("same")])
    result = chat_import.import_file(source, db, known_sids=["edge:acct:teacher@example.test"])
    assert result["sid"] == "edge:acct:teacher@example.test"
    chat_text.save_batch([{"sid": result["sid"], "url": "https://claude.ai/chat/same", "title": "Invented title",
                          "messages": [{"who": "Claude", "text": "newer old answer", "created_at": "2021-01-01T00:00:00+09:00"}]}], db)
    assert chat_import.import_file(source, db, result["sid"])["messages"] == 2
    hit = chat_text.search("oldanswer", db)[0]
    assert hit["text"] == "newer old answer"
    assert hit["seen"].startswith(datetime.now().astimezone().date().isoformat())


def test_ambiguous_email_profiles_require_a_choice(tmp_path):
    source = tmp_path / "export.zip"
    make_zip(source, [export_chat()])
    result = chat_import.import_file(source, tmp_path / "db.sqlite3",
        known_sids=["acct:teacher@example.test", "edge:acct:teacher@example.test"])
    assert result["status"] == "needs_account"


def test_overlap_requires_single_known_account_or_explicit_choice(tmp_path):
    db = tmp_path / "chat.sqlite3"
    source = tmp_path / "export.json"
    source.write_text(json.dumps([export_chat("same")]), encoding="utf-8")
    assert chat_import.import_file(source, db)["status"] == "needs_account"
    assert chat_import.import_file(source, db, "acct:chosen@example.test")["sid"] == "acct:chosen@example.test"
    # The overlapping chat now identifies exactly one existing owner when email is absent.
    unnamed = tmp_path / "conversations.json"
    unnamed.write_text(json.dumps([export_chat("same")]), encoding="utf-8")
    assert chat_import.import_file(unnamed, db)["sid"] == "acct:chosen@example.test"


def test_unknown_shape_and_broken_zip_are_explained(tmp_path):
    source = tmp_path / "unknown.json"
    source.write_text(json.dumps({"mystery": 1, "other": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="mystery"):
        chat_import.import_file(source, tmp_path / "db.sqlite3")
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip")
    with pytest.raises(ValueError, match="ZIP"):
        chat_import.import_file(bad, tmp_path / "db.sqlite3")
    malformed = tmp_path / "not-json.json"
    malformed.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON"):
        chat_import.import_file(malformed, tmp_path / "db.sqlite3")


def test_export_sample_mixed_blocks_account_scope_placeholder_and_empty_title(tmp_path):
    source, db = tmp_path / "data-2026-12-26.zip", tmp_path / "chat.sqlite3"
    placeholder = "```\\nThis block is not supported on your current device yet.\\n```"
    conversations = [
        {"uuid": "mixed", "name": "옛 대화 하나", "updated_at": "2026-11-03T02:00:00Z", "chat_messages": [
            {"sender": "human", "text": "사전 찾기 순서 알려 줘", "content": [{"type": "text", "text": "사전 찾기 순서 알려 줘"}]},
            {"sender": "assistant", "text": "먼저 기본형을 찾습니다.\\n" + placeholder + "\\n그다음 자음 순서로 봅니다.", "content": [
                {"type": "thinking", "thinking": "hidden thought"},
                {"type": "text", "text": "먼저 기본형을 찾습니다."},
                {"type": "tool_use", "input": {"email": "wrong@example.test"}},
                {"type": "tool_result", "content": [{"type": "text", "text": "tool output"}]},
                {"type": "text", "text": "그다음 자음 순서로 봅니다."},
            ]},
            {"sender": "assistant", "content": [{"type": "text", "text": "도구 없는 답"}]},
        ]},
        {"uuid": "empty", "name": "제목만 남는 대화", "chat_messages": []},
    ]
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("conversations.json", json.dumps(conversations, ensure_ascii=False))
        archive.writestr("users.json", json.dumps([{"uuid": "u1", "email_address": "fake@example.test"}]))
        archive.writestr("projects.json", json.dumps([{"creator": {"email": "project@example.test"}}]))
        archive.writestr("memories.json", "{broken but unused")
    result = chat_import.import_file(source, db, known_sids=["acct:fake@example.test"])
    assert result["chats"] == 2 and result["messages"] == 3
    assert result["sid"] == "acct:fake@example.test"
    row = chat_text.search("기본형", db)[0]
    assert row["text"].splitlines() == ["먼저 기본형을 찾습니다.", "그다음 자음 순서로 봅니다."]
    assert "hidden thought" not in row["text"] and "tool output" not in row["text"]
    placeholder_text = "\n".join(["앞 문장", "```", "This block is not supported on your current device yet.", "```", "뒤 문장"])
    assert chat_import.message_text({"text": placeholder_text}) == "\n".join(["앞 문장", "", "뒤 문장"])
    assert chat_text.search("도구없는답", db)
    with sqlite3.connect(db) as conn:
        title = conn.execute("select title from chats where url like '%/empty'").fetchone()[0]
    assert title == "제목만 남는 대화"


def test_search_is_read_only_while_another_writer_holds_immediate_lock(tmp_path):
    db, source = tmp_path / "chat.sqlite3", tmp_path / "export.zip"
    make_zip(source, [export_chat()])
    chat_import.import_file(source, db)
    locker = sqlite3.connect(db, timeout=1)
    try:
        locker.execute("BEGIN IMMEDIATE")
        assert chat_text.search("firstquestion", db)
        assert chat_text.stats(db)["messages"] == 2
    finally:
        locker.rollback()
        locker.close()


def test_screen_refresh_keeps_export_source(tmp_path):
    db, source = tmp_path / "chat.sqlite3", tmp_path / "export.zip"
    make_zip(source, [export_chat("same", [{"sender": "assistant", "text": "A complete export answer", "created_at": "2020-01-02T00:00:00Z"}])])
    sid = chat_import.import_file(source, db)["sid"]
    chat_text.save_batch([{"sid": sid, "url": "https://claude.ai/chat/same", "title": "Invented title",
                          "messages": [{"who": "Claude", "text": "A complete export answer", "created_at": "2020-01-02T00:00:00Z"}]}], db)
    with sqlite3.connect(db) as conn:
        assert conn.execute("select source from messages").fetchone()[0] == "export"


def test_failed_file_transaction_rolls_back_all_conversations(tmp_path):
    db, source = tmp_path / "db.sqlite3", tmp_path / "export.zip"
    make_zip(source, [export_chat("first"), export_chat("second")])
    with sqlite3.connect(db) as conn:
        conn.executescript("CREATE TABLE messages(id INTEGER PRIMARY KEY,sid TEXT,url TEXT,who TEXT,text TEXT,norm TEXT,ident TEXT,prefix TEXT,has_full INTEGER,when_text TEXT,seen TEXT,created_at TEXT,source TEXT); CREATE TABLE chats(sid TEXT,url TEXT,title TEXT,seen TEXT,PRIMARY KEY(sid,url)); CREATE TABLE metadata(name TEXT PRIMARY KEY,value TEXT); CREATE TRIGGER fail_second BEFORE INSERT ON messages WHEN NEW.url LIKE '%second' BEGIN SELECT RAISE(ABORT,'forced'); END;")
    with pytest.raises(sqlite3.IntegrityError):
        chat_import.import_file(source, db, "acct:chosen@example.test")
    with sqlite3.connect(db) as conn:
        assert conn.execute("select count(*) from messages").fetchone()[0] == 0
        assert conn.execute("select count(*) from chats").fetchone()[0] == 0


def test_manager_writer_can_share_wal_during_import(tmp_path):
    db, source = tmp_path / "db.sqlite3", tmp_path / "export.zip"
    make_zip(source, [export_chat(f"chat-{i}") for i in range(25)])
    errors = []
    stop = threading.Event()
    def write_screen_rows():
        i = 0
        while not stop.is_set():
            try:
                chat_text.save_batch([{"sid": "acct:screen@example.test", "url": f"https://claude.ai/chat/live-{i % 4}",
                    "messages": [{"who": "나", "text": f"screen message {i}"}]}], db)
                i += 1
            except Exception as exc:
                errors.append(exc)
    worker = threading.Thread(target=write_screen_rows)
    worker.start()
    try:
        assert chat_import.import_file(source, db)["chats"] == 25
    finally:
        stop.set()
        worker.join(5)
    assert not errors
    assert chat_text.stats(db)["chats"] >= 25


def test_large_synthetic_export_completes_within_a_minute(tmp_path):
    db, source = tmp_path / "large.sqlite3", tmp_path / "large.zip"
    conversations = []
    for c in range(3000):
        messages = [{"sender": "human" if n % 2 == 0 else "assistant", "text": f"synthetic message {c} {n} searchable word",
                    "created_at": f"2020-01-{1 + n // 8640:02d}T00:{(n // 60) % 60:02d}:{n % 60:02d}Z"}
                    for n in range(20)]
        conversations.append(export_chat(f"large-{c}", messages))
    make_zip(source, conversations)
    started = time.perf_counter()
    result = chat_import.import_file(source, db)
    elapsed = time.perf_counter() - started
    assert result["chats"] == 3000 and result["messages"] == 60000
    assert elapsed < 60
    print(f"synthetic 3,000 chats / 60,000 messages: {elapsed:.2f}s")


def test_import_process_and_search_dialog_button_reach_table(qapp, tmp_path, monkeypatch):
    import chrome_profiles as cp
    from PySide6.QtWidgets import QMainWindow
    class Mgr(QMainWindow):
        profile_info = {"Profile 1": {"sid": "acct:teacher@example.test"}}
        cfg = {"chat_history": {}, "account_chat_lists": {}}
        def sid(self, key): return self.profile_info[key]["sid"]
        def local_key(self, sid): return "Profile 1"
        def work_label(self, key): return "Fake profile"
        def group_of(self, key): return ""
    mgr = Mgr()
    monkeypatch.setattr(cp.chat_watch, "search_chats", lambda *a: [])
    source = tmp_path / "export.zip"
    make_zip(source, [export_chat("dialog-e2e")])
    monkeypatch.setattr(cp.QFileDialog, "getOpenFileNames", lambda *a: ([str(source)], ""))
    monkeypatch.setattr(cp.QMessageBox, "information", lambda *a: None)
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **kwargs: signals.append((issue, text)))
    dialog = cp.ChatSearchDialog(mgr)
    dialog.show()
    button = next(b for b in dialog.findChildren(cp.QPushButton) if b.text() == "옛 대화 파일 넣기…")
    button.click()
    deadline = time.monotonic() + 45   # PC 가 바쁘면 프로세스가 늦게 뜬다
    while time.monotonic() < deadline and not any("넣음" in text for _, text in signals):   # DB 를 만드는 중에 들여다보지 않는다
        qapp.processEvents()
        time.sleep(0.01)
    assert chat_text.search("oldanswer", chat_text.DB_PATH), getattr(dialog, "_import_lines", None)
    dialog.query.setText("oldanswer")
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline and dialog.table.rowCount() == 0:
        qapp.processEvents()
        time.sleep(0.01)
    assert dialog.table.rowCount() == 1
    assert dialog.table.item(0, 2).text() == "Invented title"
    assert any(issue == 74 and re.fullmatch(r"내보내기 파일 넣음: 대화 \d+개 · 글 \d+개 · 계정 \d+개", text)
               for issue, text in signals)
    dialog.close()


def test_known_chats_pick_the_account_when_the_export_has_no_email(tmp_path):
    source = tmp_path / "conversations.json"
    source.write_text(json.dumps([export_chat("same"), export_chat("new")]), encoding="utf-8")
    known = {"acct:a@example.test": ["https://claude.ai/chat/same"], "acct:b@example.test": ["https://claude.ai/chat/other"]}
    assert chat_import.import_file(source, tmp_path / "a.sqlite3", known_chats=known)["sid"] == "acct:a@example.test"
    known["acct:b@example.test"].append("https://claude.ai/chat/new")   # 두 계정에 걸치면 여쭙는다
    assert chat_import.import_file(source, tmp_path / "b.sqlite3", known_chats=known)["status"] == "needs_account"


def test_manifest_gives_only_claude_conversation_urls(tmp_path):
    source = tmp_path / "manifest.json"
    good = "https://claude.ai/export/x/download/y"
    source.write_text(json.dumps({"data_files": [
        {"category": "projects", "export_url": "https://claude.ai/export/x/download/p"},
        {"category": "conversations", "export_url": good},
        {"category": "conversations", "export_url": "https://evil.example/export/"}]}), encoding="utf-8")
    assert chat_import.manifest_urls(source) == [good]
    source.write_text(json.dumps([export_chat("same")]), encoding="utf-8")
    assert chat_import.manifest_urls(source) is None


def test_choosing_a_manifest_opens_the_download_in_the_chosen_profile(qapp, tmp_path, monkeypatch):
    import chrome_profiles as cp
    from PySide6.QtWidgets import QMainWindow
    opened, shown = [], []
    class Mgr(QMainWindow):
        profile_info = {"Profile 1": {"sid": "acct:teacher@example.test"}}
        cfg = {"chat_history": {}, "account_chat_lists": {}}
        def sid(self, key): return self.profile_info[key]["sid"]
        def local_key(self, sid): return "Profile 1"
        def work_label(self, key): return "Fake profile"
        def group_of(self, key): return ""
        def is_memo(self, key): return False
        def open_chat_url(self, key, url, *, quiet=False): opened.append((key, url, quiet))
    source = tmp_path / "manifest.json"
    url = "https://claude.ai/export/x/download/y"
    source.write_text(json.dumps({"data_files": [{"category": "conversations", "export_url": url}]}), encoding="utf-8")
    monkeypatch.setattr(cp.QFileDialog, "getOpenFileNames", lambda *a: ([str(source)], ""))
    monkeypatch.setattr(cp.QInputDialog, "getItem", lambda *a: ("Fake profile", True))
    monkeypatch.setattr(cp.QMessageBox, "information", lambda *a: shown.append(a[-1]))
    mgr = Mgr()
    dialog = cp.ChatSearchDialog(mgr)
    dialog.import_exports()
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline and len(shown) < 2:
        qapp.processEvents()
        time.sleep(0.01)
    assert opened == [("Profile 1", url, True)] and "받는 중" in shown[-1]
    assert dialog.import_btn.isEnabled()
    dialog.close()


def test_open_chat_url_opens_a_non_chat_address_even_from_a_non_chat_page(monkeypatch):
    import types
    import chrome_profiles as cp
    monkeypatch.setattr(cp.win32gui, "IsWindow", lambda h: True)
    monkeypatch.setattr(cp, "page_url", lambda h: "https://claude.ai/new")
    monkeypatch.setattr(cp, "prioritize_claude_hwnds", lambda hs: hs)
    mgr = types.SimpleNamespace(windows={1: {"key": "P"}}, launch_queue=[], solo_launch=set(), quiet_launch=set(), launch_next=lambda: None)
    cp.Manager.open_chat_url(mgr, "P", "https://claude.ai/export/x/download/y", quiet=True)
    assert mgr.launch_queue == [("P", "https://claude.ai/export/x/download/y", False)]
