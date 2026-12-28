import done_elsewhere as de
import chat_text


def test_only_merges_to_main_are_done():
    rows = [
        {"at": "2026-12-28T11:00:00", "subject": "Merge pull request #316 from task/T275-review"},
        {"at": "2026-12-28T11:01:00", "subject": "merge: origin/main → task/T272-review"},
        {"at": "2026-12-28T11:02:00", "subject": "Merge branch 'task/T277-check' into 'main' (MR !138)"},
    ]
    got = de.merged_at(rows)
    assert got[("PR", "316")] == "2026-12-28T11:00:00"
    assert got[("T", "T275")] == "2026-12-28T11:00:00"
    assert got[("MR", "138")] == "2026-12-28T11:02:00"
    assert ("T", "T272") not in got


def test_complete_requires_all_refs_and_merge_after_stop():
    messages = [{"who": "나", "text": "할 일: #316 · T275"},
                {"who": "Claude", "text": "[상태] 하는 일: #316 · T275"}]
    merges = [{"at": "2026-12-28T11:00:00", "subject": "Merge pull request #316 from task/T275-review"}]
    assert de.done_after(messages, merges, "2026-12-28T10:54:00") == [("PR", "316"), ("T", "T275")]
    assert de.done_after(messages, merges[:1], "2026-12-28T11:15:00") == []
    assert de.done_after(messages, [], "2026-12-28T10:54:00") == []


def test_reported_pr_316_and_t275_branch_scenario():
    messages = [{"who": "나", "text": "할 일: #316 · T275"},
                {"who": "Claude", "text": "[상태] 하는 일: #316 · 다음: T275"}]
    merges = [
        {"at": "2026-12-28T11:15:00", "subject": "Merge pull request #316 from task/T316-work"},
        {"at": "2026-12-28T11:01:00", "subject": "Merge pull request #322 from task/T275-review-screen"},
    ]
    assert de.done_after(messages, merges, "2026-12-28T10:54:00") == [("PR", "316"), ("T", "T275")]


def test_saved_chat_text_flows_into_remaining_refs(tmp_path):
    path = tmp_path / "chat.sqlite3"
    chat_text.save_batch([{"sid": "acct", "url": "https://claude.ai/chat/x", "title": "계속",
                           "messages": [{"who": "나", "text": "할 일: PR #316 · T275"},
                                        {"who": "Claude", "text": "[상태] 다음: T275 계속"}]}], path)
    messages = de.read_messages(path, "acct", "https://claude.ai/chat/x")
    assert de.remaining_refs(messages) == [("T", "T275")]
