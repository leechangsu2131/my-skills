import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from diagnostic_log import record_event


def test_record_event_keeps_safe_fields_and_drops_page_data(tmp_path):
    path = tmp_path / "diagnostics" / "events.jsonl"

    assert record_event(
        "active_page_scan", path=path, component="text_scanner", page_kind="claude",
        message_count=2, streaming=False, page_text="private conversation",
        url="https://claude.ai/chat/private", title="private title",
        error_type="RuntimeError: private detail",
    )

    row = json.loads(path.read_text(encoding="utf-8"))
    assert row["event"] == "active_page_scan"
    assert row["component"] == "text_scanner"
    assert row["page_kind"] == "claude"
    assert row["message_count"] == 2
    assert row["streaming"] is False
    assert not {"page_text", "url", "title", "error_type"} & row.keys()
    assert "private" not in path.read_text(encoding="utf-8")


def test_record_event_rotates_bounded_files(tmp_path):
    path = tmp_path / "events.jsonl"
    for retry in range(8):
        assert record_event("scan", path=path, max_bytes=150, backups=2,
                            component="text_scanner", reason="foreground_window", retry=retry)

    assert path.is_file()
    assert (tmp_path / "events.1.jsonl").is_file()
    assert (tmp_path / "events.2.jsonl").is_file()
    assert not (tmp_path / "events.3.jsonl").exists()
    for file in tmp_path.glob("events*.jsonl"):
        for line in file.read_text(encoding="utf-8").splitlines():
            assert json.loads(line)["event"] == "scan"


def test_record_event_is_thread_safe(tmp_path):
    path = tmp_path / "events.jsonl"
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(
            lambda n: record_event("parallel_scan", path=path, retry=n), range(80)
        ))

    assert all(results)
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 80


def test_record_event_failure_does_not_escape(tmp_path):
    parent_file = tmp_path / "not-a-directory"
    parent_file.write_text("x", encoding="utf-8")

    assert record_event("scan", path=parent_file / "events.jsonl") is False
