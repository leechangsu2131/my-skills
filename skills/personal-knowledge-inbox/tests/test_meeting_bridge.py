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
    result = shared / "minutes" / "2026-12-30-완료"
    result.mkdir(parents=True)
    (result / "source.sha256").write_text("a" * 64)
    (result / "정리본.md").write_text("# 정리")
    (result / "결정할 것.md").write_text("## 뜻이 모인 것\n| 제목 | 뜻 | 빈칸 | 시각 |\n|---|---|---|---|\n| 안건 | 뜻 | | |\n## 의견이 갈린 것\n- 없음\n")
    module = SimpleNamespace(_shared_minutes_root=lambda: shared,
                             run=lambda source, **kwargs: calls.append((source, kwargs)) or result)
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
    rows = [line for line in (shared / "회의 목록.md").read_text(encoding="utf-8").splitlines() if line.startswith("- [")]
    assert len(rows) == 2
    assert any("완료" in row and "모인 것 1 · 고를 것 0 · 확인할 것 0 · 말없이 넘어간 것 0" in row
               for row in rows)
    assert any("다른 PC 기록" in row for row in rows)


def test_meeting_index_collapses_same_hash_and_shows_failure_status(tmp_path):
    shared = tmp_path / "shared"
    root = shared / "minutes"
    first, renamed = root / "2026-12-30-옛제목", root / "2026-12-30-새제목"
    for folder in (first, renamed):
        folder.mkdir(parents=True)
        (folder / "source.sha256").write_text("b" * 64)
        (folder / "정리본.md").write_text("# 회의 정리\n")
        (folder / "결정할 것.md").write_text(
            "## 뜻이 모인 것\n| 정할 것 | 모인 뜻 | 아직 비어 있는 것 | 시각 |\n|---|---|---|---|\n| 안건 | 뜻 | | 00:00:10 |\n"
            "## 의견이 갈린 것\n- 운영안\n  가 첫째\n  나 둘째\n"
            "## 이야기만 나오고 안이 없는 것\n- 안건을 더 확인\n")
    module = SimpleNamespace(_shared_minutes_root=lambda: shared)
    collect._update_meeting_index(module, renamed, {"recorded":"2026-12-30"}, failure="구간 실패")
    rows = [line for line in (shared / "회의 목록.md").read_text(encoding="utf-8").splitlines() if line.startswith("- [")]
    assert len(rows) == 1
    assert "다음 21:00 에 이어서" in rows[0]
    assert "모인 것 1 · 고를 것 1 · 확인할 것 1 · 말없이 넘어간 것 0" in rows[0]
    collect._update_meeting_index(module, renamed, {"recorded":"2026-12-30"}, failure="세 번 실패", stopped=True)
    rows = [line for line in (shared / "회의 목록.md").read_text(encoding="utf-8").splitlines() if line.startswith("- [")]
    assert len(rows) == 1 and "멈춤 (세 번 실패)" in rows[0]


def test_meeting_index_counts_agenda_shapes_and_legacy_fallback(tmp_path):
    shared = tmp_path / "shared"
    root = shared / "minutes"
    current = root / "2026-12-30-새모양"
    current.mkdir(parents=True)
    (current / "결정할 것.md").write_text(
        "## 말없이 넘어간 것 — 안으로 내면 되는 것\n"
        "### 첫 안건 (00:00:01)\n- 있었던 일\n- 정해졌다고 볼 점\n- 아직이라고 볼 점\n- 확인할 말\n"
        "### 둘째 안건 (00:00:02)\n- 있었던 일\n- 정해졌다고 볼 점\n- 아직이라고 볼 점\n- 확인할 말\n"
        "## 의견이 갈린 것 — 골라야 함\n"
        "**상담실 위치** (00:00:03)\n- 가. 첫째\n- 나. 둘째\n"
        "**물놀이** (00:00:04)\n- 가. 첫째\n- 나. 둘째\n"
        "## 뜻이 모인 것\n| 정할 것 | 뜻 | 빈칸 | 시각 |\n|---|---|---|---|\n| 하나 | 모임 | | 00:00:05 |\n| 둘 | 모임 | | 00:00:06 |\n| 없음 |  |  |  |\n"
        "## 이야기만 나오고 안이 없는 것\n- 하나 (00:00:07)\n- 없음.\n"
        "## 먼저 확인하면 결정이 쉬워지는 것\n1. 하나 확인\n2. 둘 확인\n3. 없음\n",
        encoding="utf-8")
    legacy = root / "2026-12-29-옛모양"
    legacy.mkdir()
    (legacy / "결정할 것.md").write_text(
        "## 말없이 넘어간 것 — 안으로 내면 되는 것\n- 옛 안건\n- 없음\n"
        "## 의견이 갈린 것 — 고를 안\n- 옛 안건\n- 없음.\n"
        "## 뜻이 모인 것\n- 옛 모인 뜻\n- 없음\n"
        "## 이야기만 나오고 안이 없는 것\n- 옛 이야기\n- 없음.\n"
        "## 먼저 확인하면 결정이 쉬워지는 것\n- 옛 확인\n- 없음\n",
        encoding="utf-8")
    module = SimpleNamespace(_shared_minutes_root=lambda: shared)
    collect._update_meeting_index(module, current, {"recorded":"2026-12-30"})
    rows = (shared / "회의 목록.md").read_text(encoding="utf-8").splitlines()
    current_row = next(row for row in rows if "새모양" in row)
    legacy_row = next(row for row in rows if "옛모양" in row)
    assert "모인 것 2 · 고를 것 2 · 확인할 것 3 · 말없이 넘어간 것 2" in current_row
    assert "모인 것 1 · 고를 것 1 · 확인할 것 2 · 말없이 넘어간 것 1" in legacy_row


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


def test_unreadable_meeting_index_does_not_retry_completed_minutes(monkeypatch, tmp_path):
    _quiet_prep(monkeypatch)
    transcript = tmp_path / "transcript.txt"
    transcript.write_text("전사", encoding="utf-8")
    result = tmp_path / "완료"
    result.mkdir()
    module = SimpleNamespace(_shared_minutes_root=lambda: tmp_path / "shared",
                             run=lambda *_a, **_k: result)
    monkeypatch.setattr(collect, "_load_minutes_module", lambda: module)
    monkeypatch.setattr(collect, "_update_meeting_index",
                        lambda *_a, **_k: (_ for _ in ()).throw(UnicodeDecodeError("utf-8", b"\xb6", 0, 1, "invalid start byte")))
    monkeypatch.setattr(collect, "new_drops", lambda *_a: ([transcript], []))
    monkeypatch.setattr(collect, "match_audio", lambda *_a: None)
    monkeypatch.setattr(collect, "copy_source", lambda path: path)
    monkeypatch.setattr(collect, "summarize", lambda _p, item, _ask: item.update(note_kind="회의"))
    st = {"items": [], "files": {}, "keep_hashes": {}}
    collect.prep(st, log=lambda *_: None)
    item = st["items"][0]
    assert item["minutes_status"] == "완료"
    assert item.get("minutes_attempts", 0) == 0
    assert item["status"] == "요약 대기"
