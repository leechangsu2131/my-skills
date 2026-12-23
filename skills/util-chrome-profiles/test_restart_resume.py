"""ISSUE-188: 다시 켤 때 '이어서 했음' 표시가 사라져 끝난 대화에 '다음'을 또 보내던 것."""
import json

import pytest

import chrome_profiles as cp
import writer_lock as wl
from test_chrome_profiles_ui import _make_manager, qapp  # noqa: F401

SID = "acct:b@example.com"
RECORD = {"state": "interrupted", "at": "2026-12-23T06:24", "title": "77 검토"}


@pytest.fixture
def mgr(qapp, tmp_path, monkeypatch):  # noqa: F811
    m = _make_manager(tmp_path, monkeypatch)
    yield m
    m.close()


def test_restart_takes_own_pending(mgr):
    disk = {**mgr.cfg_to_file(), "closed_states": {SID: dict(RECORD)}}
    ours = json.loads(json.dumps(disk))
    ours["closed_states"][SID]["opened"] = "2026-12-23T10:22"
    ours["todo_items"] = {"t1": {"text": "안 보낸 일", "state": "todo"}}
    wl.write_pending(wl.pending_path(cp.CONFIG, wl.this_pc()), wl.this_pc(), disk, ours, at="2026-12-23T10:22:10")
    mgr.cfg = json.loads(json.dumps(disk))
    mgr._take_own_pending()
    assert mgr.cfg["closed_states"][SID]["opened"] == "2026-12-23T10:22"
    assert mgr.cfg["todo_items"]["t1"]["text"] == "안 보낸 일"


def test_already_merged_pending_is_ignored(mgr):
    disk = {**mgr.cfg_to_file(), "todo_items": {}, "pending_applied": {wl.this_pc(): "2026-12-23T10:33:00"}}
    ours = {**disk, "todo_items": {"t1": {"text": "옛것", "state": "todo"}}}
    wl.write_pending(wl.pending_path(cp.CONFIG, wl.this_pc()), wl.this_pc(), disk, ours, at="2026-12-23T10:22:10")
    mgr.cfg = json.loads(json.dumps(disk))
    mgr._take_own_pending()
    assert mgr.cfg["todo_items"] == {}


def _resume(mgr, monkeypatch, last_reply, record_last="", who="Claude"):
    typed = []
    monkeypatch.setattr(mgr, "run_group_mode", lambda *a, **k: (typed.append(1) or (["x — '다음' 보냄"], [])))
    monkeypatch.setattr(mgr, "_watch_resume_reply", lambda *a, **k: None)
    monkeypatch.setattr(mgr, "_check_resume_reply_watch", lambda *a, **k: None)
    monkeypatch.setattr(mgr, "notify", lambda *a, **k: None)
    monkeypatch.setattr(mgr, "note_watch_result", lambda *a, **k: None)
    monkeypatch.setattr(mgr, "closed_state", lambda key: {**RECORD, "last": record_last})
    handled = []
    monkeypatch.setattr(mgr, "spent_handled", handled.append)
    mgr.windows = {}
    mgr.replies = {77: {"status": "끝남", "chat": {"messages": [{"who": who, "text": last_reply}]}}}
    mgr._run_resume_typing({"key": "Profile 2", "hwnd": 77, "label": "182", "before_count": 1})
    mgr.replies = {}
    return bool(typed), handled


def test_finished_or_asking_chat_is_not_typed(mgr, monkeypatch):
    assert _resume(mgr, monkeypatch, "모두 완료했습니다.") == (False, [77])
    assert _resume(mgr, monkeypatch, "어느 쪽으로 할까요?") == (False, [77])


def test_really_cut_chat_is_still_typed(mgr, monkeypatch):
    assert _resume(mgr, monkeypatch, "모두 완료했습니다.", record_last="모두 완료했습니다.")[0]   # 닫을 때와 같은 글
    assert _resume(mgr, monkeypatch, "이제 시험을 돌리는 중입니다")[0]
    assert _resume(mgr, monkeypatch, "77 검토해 줘", who="나")[0]                              # 내 글 뒤 답이 없음


def test_unreadable_queue_file_is_kept(mgr, tmp_path, monkeypatch):
    path = tmp_path / "q" / "send_queue.json"
    path.parent.mkdir()
    path.write_text("{깨짐", encoding="utf-8")
    monkeypatch.setattr(mgr, "_send_queue_path", lambda: path)
    mgr._load_send_queue(now=1.0)
    kept = list(path.parent.glob("send_queue.broken-*.json"))
    assert len(kept) == 1 and kept[0].read_text(encoding="utf-8") == "{깨짐" and not path.exists()


def test_queue_save_failure_is_shown(mgr, monkeypatch):
    seen = []
    monkeypatch.setattr(mgr, "_note_reply_failure", lambda name, why: seen.append(name))

    def boom(*a, **k):
        raise PermissionError("막힘")
    mgr.send_queue.add("https://claude.ai/chat/a", 1, "Profile 1", "1", "답", 1.0)
    with monkeypatch.context() as patch:
        patch.setattr(cp, "write_json_atomic", boom)
        mgr._save_send_queue()
    assert seen == ["보낼 답 저장"]
    mgr.send_queue.fail_now("https://claude.ai/chat/a", "시험", 2.0)
    mgr.send_queue.take_failed("https://claude.ai/chat/a")
