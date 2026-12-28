from __future__ import annotations

import sqlite3
import threading
import re

import chat_text


def test_confirm_signal_patterns():
    stored = re.compile(r"확인 신호 — 대화 글 모음: 대화 \d+개 · 글 \d+개 · \d+(?:\.\d+)?MB \(ISSUE-74\)")
    found = re.compile(r"확인 신호 — 본문에서 찾음: \d+개 대화 · \d+ms \(ISSUE-74\)")
    assert stored.fullmatch("확인 신호 — 대화 글 모음: 대화 12개 · 글 345개 · 1.2MB (ISSUE-74)")
    assert found.fullmatch("확인 신호 — 본문에서 찾음: 2개 대화 · 127ms (ISSUE-74)")


def row(messages, *, url="https://claude.ai/chat/fake-chat-1", title="가짜 제목"):
    return {"sid": "fake-account", "url": url, "title": title, "messages": messages}


def test_repeated_read_and_longer_text_update(tmp_path):
    db = tmp_path / "chat.sqlite3"
    short = "가짜 내용 " + "반복 문장 " * 10
    long = short + " 뒤에 더 긴 답"
    chat_text.save_batch([row([{"who": "Claude", "text": short}])], db)
    chat_text.save_batch([row([{"who": "Claude", "text": short}]), row([{"who": "Claude", "text": long}])], db)
    hits = chat_text.search("더 긴 답", db)
    assert len(hits) == 1 and hits[0]["text"] == long
    with sqlite3.connect(db) as conn:
        assert conn.execute("select count(*) from messages").fetchone()[0] == 1


def test_text_identity_keeps_full_in_either_arrival_order(tmp_path):
    db = tmp_path / "chat.sqlite3"
    text = "같은 답의 앞부분"
    full = "같은 답의 앞부분\n\n- 온전한 목록\n- 코드: print('fake')"
    for url, first, second in (
        ("https://claude.ai/chat/fake-chat-1", {"text": text, "ident": text},
         {"text": full, "ident": text, "full": True}),
        ("https://claude.ai/chat/fake-chat-2", {"text": full, "ident": text, "full": True},
         {"text": text, "ident": text}),
    ):
        chat_text.save_batch([row([{"who": "Claude", **first}], url=url)], db)
        chat_text.save_batch([row([{"who": "Claude", **second}], url=url)], db)
        hit = next(x for x in chat_text.search("온전한 목록", db) if x["url"] == url)
        assert hit["text"] == full
    with sqlite3.connect(db) as conn:
        assert conn.execute("select count(*) from messages").fetchone()[0] == 2


def test_same_first_80_but_different_long_texts_both_remain(tmp_path):
    db = tmp_path / "chat.sqlite3"
    head = "가" * 80
    one, two = head + "첫 갈래", head + "다른 갈래"
    chat_text.save_batch([row([{"who": "나", "text": one}], url="https://claude.ai/chat/fake-chat-1"),
                          row([{"who": "나", "text": two}], url="https://claude.ai/chat/fake-chat-2")], db)
    assert {x["text"] for x in chat_text.search("갈래", db)} == {one, two}


def test_streaming_reply_is_skipped_and_full_reply_is_kept():
    chat = {"url": "https://claude.ai/chat/fake-chat-1", "streaming": True, "messages": [
        {"who": "나", "text": "내 가짜 질문"},
        {"who": "Claude", "text": "잘린 답", "full": "화면에서 읽은 온전한 가짜 답"},
    ]}
    saved = chat_text.read_row(chat, "fake-account", "제목")
    assert [m["text"] for m in saved["messages"]] == ["내 가짜 질문"]
    chat["streaming"] = False
    saved = chat_text.read_row(chat, "fake-account", "제목")
    assert saved["messages"][-1]["text"] == "화면에서 읽은 온전한 가짜 답"


def test_missing_or_changed_address_is_not_saved():
    chat = {"url": None, "messages": [{"who": "나", "text": "가짜 글"}]}
    assert chat_text.read_row(chat, "fake-account") is None
    chat["url"] = "https://claude.ai/recents"
    assert chat_text.read_row(chat, "fake-account") is None


def test_read_messages_attaches_only_same_address_from_before_and_after(monkeypatch):
    import chrome_profiles as cp

    class Elements:
        Length = 0
        def GetElement(self, _index): raise AssertionError
    class Doc:
        def FindAll(self, *_args): return Elements()
    class Element:
        def FindFirst(self, *_args): return Doc()
    class Window:
        def __init__(self): self.Element = Element()
    class Auto:
        class PropertyId: ControlTypeProperty = 1; AriaRoleProperty = 2
        class ControlType: DocumentControl = 3; TextControl = 4
        def ControlFromHandle(self, _hwnd): return Window()
    class Client:
        def CreatePropertyCondition(self, *_args): return object()

    monkeypatch.setattr(cp, "_uia", lambda: (Auto(), Client()))
    monkeypatch.setattr(cp, "_has_visible_button", lambda *_args: False)
    urls = iter(("https://claude.ai/chat/fake-chat-1", "https://claude.ai/chat/fake-chat-1"))
    monkeypatch.setattr(cp, "page_url", lambda _hwnd: next(urls))
    assert cp.read_messages(7)["url"] == "https://claude.ai/chat/fake-chat-1"
    urls = iter(("https://claude.ai/chat/fake-chat-1", "https://claude.ai/chat/fake-chat-2"))
    monkeypatch.setattr(cp, "page_url", lambda _hwnd: next(urls))
    assert cp.read_messages(7)["url"] is None


def test_two_letter_spacing_case_and_like_metacharacters(tmp_path):
    db = tmp_path / "chat.sqlite3"
    chat_text.save_batch([row([{"who": "나", "text": "사 전 %_\\ 별도글"}], url="https://claude.ai/chat/fake-chat-1"),
                          row([{"who": "Claude", "text": "사전 다른 글"}], url="https://claude.ai/chat/fake-chat-2")], db)
    assert len(chat_text.search("사전", db)) == 2
    assert len(chat_text.search("사 전", db)) == 2
    assert len(chat_text.search("%_\\", db)) == 1
    assert len(chat_text.search("사전 별도글", db)) == 1
    assert not chat_text.search("사전 없는말", db)


def test_title_and_body_merge_old_response_discard_and_selection(qapp, tmp_path, monkeypatch):
    import chrome_profiles as cp
    from PySide6.QtWidgets import QMainWindow

    class Mgr(QMainWindow):
        def __init__(self):
            super().__init__()
            self.cfg = {"chat_history": {}, "account_chat_lists": {}}
            self.opened = []
        def local_key(self, sid): return "Profile 1"
        def work_label(self, key): return "가짜 프로필"
        def group_of(self, key): return "가짜 그룹"
        def is_memo(self, key): return False
        def open_chat_url(self, key, url): self.opened.append((key, url))
        def statusBar(self): return self
        def showMessage(self, *args): pass

    monkeypatch.setattr(cp.chat_watch, "search_chats", lambda *_: [
        {"sid": "fake-account", "url": "https://claude.ai/chat/fake-chat-1", "title": "사전 제목",
         "project": "", "seen": "2026-12-26T10:00", "list": ""},
        {"sid": "fake-account", "url": "https://claude.ai/chat/fake-chat-2", "title": "다른 제목",
         "project": "", "seen": "2026-12-26T09:00", "list": ""},
    ])
    dialog = cp.ChatSearchDialog(Mgr())
    dialog._debounce.stop()
    dialog.show()
    qapp.processEvents()
    first_key = (dialog.rows[0]["sid"], dialog.rows[0]["url"])
    dialog.table.selectRow(1)
    token = dialog._generation - 1
    dialog._body_finished((True, (token, [{"sid": "fake-account", "url": "https://claude.ai/chat/fake-chat-1",
                                         "title": "갱신 제목", "who": "나", "text": "사전 본문 찾음",
                                         "seen": "2026-12-26T11:00", "when": "", "match_count": 1}],
                                  {"chats": 2, "messages": 2, "first_day": "2026-12-26", "bytes": 100}, 2), None, 2))
    assert len(dialog.rows) == 2
    assert dialog.rows[0]["snippet"] == ""
    dialog._body_finished((True, (dialog._generation, [{"sid": "fake-account", "url": first_key[1],
                                                        "title": "갱신 제목", "who": "나", "text": "사전 본문 찾음",
                                                        "seen": "2026-12-26T11:00", "when": "", "match_count": 1}],
                                  {"chats": 2, "messages": 2, "first_day": "2026-12-26", "bytes": 100}, 2), None, 2))
    assert len(dialog.rows) == 2
    assert sum(bool(r["snippet"]) for r in dialog.rows) == 1
    assert (dialog.current(dialog.table.currentRow())["sid"], dialog.current(dialog.table.currentRow())["url"]) == ("fake-account", "https://claude.ai/chat/fake-chat-2")
    dialog.query.setText("사전")
    dialog._debounce.stop()
    dialog._body_finished((True, (dialog._generation, [{"sid": "fake-account", "url": first_key[1],
                                                        "title": "갱신 제목", "who": "나", "text": "앞 문장에 사전 본문 찾음 뒤 문장",
                                                        "seen": "2026-12-26T11:00", "when": "", "match_count": 1}],
                                  {"chats": 2, "messages": 2, "first_day": "2026-12-26", "bytes": 100}, 3), None, 3))
    dialog.reject()
    dialog._body_finished((True, (dialog._generation, [], {"chats": 0, "messages": 0, "first_day": "2026-12-26", "bytes": 0}, 1), None, 1))


def test_typed_word_shows_body_result_through_the_real_background_search(qapp, tmp_path, monkeypatch):
    """글자를 친 것부터 표에 '찾은 글'이 나오기까지 진짜 길로 — 받는 함수만 직접 불러서는 신호 모양이 틀린 것을 못 잡았다."""
    import time
    import chrome_profiles as cp
    from test_chrome_profiles_ui import _make_manager
    mgr = _make_manager(tmp_path, monkeypatch)
    url = "https://claude.ai/chat/fake-old"
    chat_text.save_batch([{"sid": "acct:a@example.com", "url": url, "title": "지어낸 옛 대화",
                           "messages": [{"who": "Claude", "text": "먼저 국어 사전에서 기본형을 찾습니다"}]}])
    dialog = cp.ChatSearchDialog(mgr)
    dialog.show()
    dialog.query.setText("국어사전")
    deadline = time.monotonic() + 20
    while not dialog._body_rows and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert [(r["url"], r["snippet"]) for r in dialog.rows] == [(url, "Claude: 먼저 국어 사전에서 기본형을 찾습니다")]
    assert "모아 둔 대화 1개" in dialog.note.text()
    assert dialog.note.height() >= dialog.note.fontMetrics().lineSpacing() * 2
    dialog.reject()


def test_writer_only_touches_disk_on_background_thread(tmp_path, monkeypatch):
    db = tmp_path / "chat.sqlite3"
    monkeypatch.setattr(chat_text, "DB_PATH", db)
    caller = threading.get_ident()
    disk_threads = []
    real = chat_text._connect
    def track(path=None):
        disk_threads.append(threading.get_ident())
        return real(path)
    monkeypatch.setattr(chat_text, "_connect", track)
    chat_text.enqueue(row([{"who": "나", "text": "가짜 비동기"}]))
    assert chat_text.flush(1)
    assert disk_threads and all(t != caller for t in disk_threads)


def test_broken_database_reports_one_error_without_raising(tmp_path, monkeypatch):
    db = tmp_path / "broken.sqlite3"
    db.write_bytes("깨진 가짜 데이터베이스".encode("utf-8"))
    monkeypatch.setattr(chat_text, "DB_PATH", db)
    errors = []
    chat_text.set_callbacks(on_error=lambda exc: errors.append(type(exc).__name__))
    chat_text.enqueue(row([{"who": "나", "text": "가짜"}]))
    assert chat_text.flush(1)
    assert not errors
    assert db.exists()
    assert list(tmp_path.glob("broken.broken-*.sqlite3"))
    chat_text.set_callbacks()
