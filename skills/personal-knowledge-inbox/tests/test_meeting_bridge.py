from pathlib import Path
import hashlib
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import collect


def _quiet_prep(monkeypatch):
    monkeypatch.setattr(collect, "audio_dirs", lambda: [Path("unused")])
    monkeypatch.setattr(collect, "new_audio", lambda *_a, **_k: [])
    monkeypatch.setattr(collect, "new_recorder", lambda *_a, **_k: [])
    monkeypatch.setattr(collect, "new_lessons", lambda *_a, **_k: [])
    monkeypatch.setattr(collect, "new_drops", lambda *_a, **_k: ([], []))
    monkeypatch.setattr(collect, "auto_inbox", lambda *_a, **_k: None)
    monkeypatch.setattr(collect, "cfg", lambda key, default="": "1" if key == "MEETING_MINUTES" else default)


def test_bridge_runs_only_new_meeting_transcripts_after_other_prep(monkeypatch, tmp_path):
    _quiet_prep(monkeypatch)
    transcript = tmp_path / "transcript.txt"
    transcript.write_text("회의 전사", encoding="utf-8")
    calls = []
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / "회의 목록.md").write_text("# 회의 목록\n\n- [2026-12-29] 다른 PC 기록 — 완료 — 그대로 둠\n", encoding="utf-8")
    module = SimpleNamespace(_shared_minutes_root=lambda: shared,
                             run=lambda source, **kwargs: calls.append((source, kwargs)) or tmp_path / "result")
    monkeypatch.setattr(collect, "_load_minutes_module", lambda: module)
    monkeypatch.setattr(collect, "new_drops", lambda *_a: ([transcript], []))
    monkeypatch.setattr(collect, "match_audio", lambda *_a: None)
    monkeypatch.setattr(collect, "copy_source", lambda _p: transcript)
    monkeypatch.setattr(collect, "summarize", lambda _p, item, _ask: item.update(note_kind="회의"))
    st = {"items": [], "files": {}, "keep_hashes": {}}
    collect.prep(st, ask=lambda *_: "", log=lambda *_: None)
    item = st["items"][0]
    assert len(calls) == 1 and item["minutes_status"] == "완료"
    assert item["status"] == "요약 대기"  # 회의 상태는 원래 status와 별도
    assert (shared / "회의 목록.md").is_file()
    assert "다른 PC 기록" in (shared / "회의 목록.md").read_text(encoding="utf-8")


def test_bridge_default_off_does_not_call_minutes(monkeypatch, tmp_path):
    _quiet_prep(monkeypatch)
    monkeypatch.setattr(collect, "cfg", lambda key, default="": default)
    calls = []
    monkeypatch.setattr(collect, "_load_minutes_module", lambda: SimpleNamespace(
        run=lambda *_a, **_k: calls.append(1)))
    item = {"no": 1, "kind": "녹음", "status": "완료", "note_kind": "회의",
            "minutes_eligible": True}
    st = {"items": [item], "files": {}, "keep_hashes": {}}
    collect.prep(st, log=lambda *_: None)
    assert calls == []
    assert "minutes_status" not in item


def test_bridge_toggle_old_items_hint_and_nonmeeting(monkeypatch, tmp_path):
    _quiet_prep(monkeypatch)
    calls = []
    monkeypatch.setattr(collect, "_load_minutes_module", lambda: SimpleNamespace(run=lambda *_a, **_k: calls.append(1)))
    old = {"no": 1, "kind": "녹음", "status": "완료", "note_kind": "회의", "transcript": "missing"}
    hint = {"no": 2, "kind": "녹음", "status": "완료", "note_kind": "회의", "hint": "수업", "minutes_eligible": True}
    other = {"no": 3, "kind": "녹음", "status": "완료", "note_kind": "연수", "minutes_eligible": True}
    st = {"items": [old, hint, other], "files": {}, "keep_hashes": {}}
    collect.prep(st, log=lambda *_: None)
    assert calls == [] and "minutes_eligible" not in old


def test_bridge_retries_then_stops_after_three_without_changing_status(monkeypatch, tmp_path):
    _quiet_prep(monkeypatch)
    monkeypatch.setattr(collect, "_load_minutes_module", lambda: SimpleNamespace(
        _shared_minutes_root=lambda: None,
        run=lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("일부러 실패"))))
    transcript = tmp_path / "transcript.txt"
    transcript.write_text("전사", encoding="utf-8")
    item = {"no": 4, "kind": "녹음", "status": "요약 완료", "note_kind": "회의",
            "transcript": str(transcript), "minutes_eligible": True, "minutes_attempts": 2}
    st = {"items": [item], "files": {}, "keep_hashes": {}}
    collect.prep(st, log=lambda *_: None)
    assert item["minutes_status"] == "중단" and item["minutes_attempts"] == 3
    assert item["status"] == "요약 완료" and "일부러 실패" in item["minutes_error"]
