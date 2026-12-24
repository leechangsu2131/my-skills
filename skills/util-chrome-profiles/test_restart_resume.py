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


REPORT_168 = ("6줄이 모두 OK인지만 봐 주세요(교사 메뉴 숨김 시험이에요). 그 뒤 「합쳐」라고 하시면 합칠게요. "
              "남은 것(참고) AGENTS.MD 목차 줄은 아직 못 넣었어요. 실서버에서 만들어 보는 확인은 아직 대기 중이에요.")


def test_waiting_for_teacher_word_is_not_typed(mgr, monkeypatch):
    """ISSUE-213 — 12-24 168: 닫은 뒤 일이 진행돼 선생님 말을 기다리는데 '합칠게요'를 진행 중으로 읽어 '다음'을 보냄."""
    assert _resume(mgr, monkeypatch, REPORT_168, record_last="그다음 저장소에 올릴게요.") == (False, [77])
    assert _resume(mgr, monkeypatch, "모두 마쳤습니다. 필요하시면 더 고치겠습니다.") == (False, [77])
    # 스스로 하던 일이 끊긴 것·사용량으로 잘린 답은 그대로 보낸다
    assert _resume(mgr, monkeypatch, "시험이 통과하면 저장소에 올릴게요.", record_last="앞 답")[0]
    assert _resume(mgr, monkeypatch, "어느 쪽으로 할까요? 일시 중지됨: 무료 사용량은 오후 4:10 이후 다시 제공됩니다.")[0]


def test_waiting_words():
    for text in (REPORT_168, "결과를 붙여 주시면 확인하겠습니다.", "승인하시면 바로 올리겠습니다.",
                 "정해 주시면 합치기 작업과, 안내서에 「끝낼 때 지식 쌓기」 한 줄을 넣는 일의 문구를 보여 드리겠습니다."):
        assert cp.reply_finish_state(text)[0] == "asking", text
    assert cp.extract_ask_sentence(REPORT_168).startswith("그 뒤 「합쳐」라고 하시면")
    assert cp.reply_finish_state("다 끝냈습니다. 틀린 곳이 있으면 알려 주시면 고치겠습니다.")[0] == "finished"
    assert cp.reply_finish_state("시험이 통과하면 저장소에 올릴게요.")[0] == "midway"


def test_one_by_one_does_not_type_when_settled(mgr, monkeypatch):
    typed, clicks = [], []
    monkeypatch.setattr(mgr, "run_group_mode", lambda *a, **k: (typed.append(1) or (["x — '다음' 보냄"], [])))
    monkeypatch.setattr(cp, "auto_click_once", lambda hwnd, names: clicks.append(hwnd))
    for name in ("notify", "note_watch_result", "spent_handled", "step_one_by_one",
                 "_watch_resume_reply", "_check_resume_reply_watch"):
        monkeypatch.setattr(mgr, name, lambda *a, **k: None)
    monkeypatch.setattr(mgr, "label", lambda hwnd: "168")
    monkeypatch.setattr(mgr, "closed_state", lambda key: {**RECORD, "last": "그다음 저장소에 올릴게요."})
    mgr.windows = {77: {"key": "Profile 2"}}
    mgr.one_by_one = {"active": {"Profile 2": {}}, "queue": [], "done": 0, "total": 1}
    try:
        mgr.replies = {77: {"status": "끝남", "chat": {"messages": [{"who": "Claude", "text": REPORT_168}]}}}
        mgr.continue_interrupted(77, send=True)
        assert not typed and clicks == [77] and mgr._last_continue_result["Profile 2"][0] == "none"
        mgr.replies = {77: {"status": "보낸 뒤 대기", "chat": {"messages": [{"who": "나", "text": "검토해 줘"}]}}}
        mgr.continue_interrupted(77, send=True)
        assert typed == [1]
    finally:
        mgr.windows, mgr.replies, mgr.one_by_one = {}, {}, None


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
