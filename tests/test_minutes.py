import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "admin-meeting-board"))
import minutes


def test_quote_time_uses_continuation_line_timestamp_and_ignores_punctuation():
    chunk = "[00:01:00] speaker: first clause,\nsecond clause!\n[00:02:00] repeated words.\n[00:02:30] repeated words!"
    assert minutes._quote_time(chunk, "second clause") == "00:01:00"
    assert minutes._quote_time(chunk, "REPEATED, words") == "00:02:00"


def test_quote_time_uses_first_starting_line_across_two_timestamps():
    chunk = "[00:01:00] this sentence starts\n[00:02:00] and it ends here."
    assert minutes._quote_time(chunk, "this sentence starts and it ends here") == "00:01:00"


def test_context_includes_continuation_lines():
    transcript = "[00:01:00] first line\ncontinuation\n[00:02:30] another line\n[00:04:00] distant line"
    context = minutes._context(transcript, "[00:01:00] item")
    assert "continuation" in context
    assert "distant line" not in context


def test_normalize_draft_adds_brackets_and_recognized_section_headings():
    draft = "### 정한 것\n- 00:01:00 decision\n"
    normalized = minutes._normalize_draft(draft)
    assert "## 정한 것" in normalized
    assert "- [00:01:00] decision" in normalized
    assert len(minutes._timed_rows(normalized)) == 1


def test_trim_discussion_reduces_text_without_touching_decisions():
    draft = "# 회의 정리\n\n## 정한 것\n- [00:01:00] decision\n\n## 더 논의할 것\n" + "- [00:02:00] " + ("x" * 100) + "\n"
    trimmed = minutes._trim_discussion(draft, 100)
    assert "decision" in trimmed
    assert len(trimmed) <= 100


def test_cap_sections_limits_confirmation_and_discussion_only():
    draft = "## 확인 필요한 것\n" + "".join(f"- [00:00:0{i}] confirm\n" for i in range(1, 7))
    draft += "## 정한 것\n- [00:00:07] decision\n## 더 논의할 것\n"
    draft += "".join(f"- [00:00:0{i}] discuss\n" for i in range(1, 10))
    result = minutes._cap_sections(draft)
    assert result.count("confirm") == 5
    assert result.count("decision") == 1
    assert result.count("discuss") == 8


def test_unverified_candidates_reach_merge_and_are_marked_for_confirmation(tmp_path: Path):
    source = tmp_path / "transcript.txt"
    source.write_text("[00:01:00] transcript line\n", encoding="utf-8")
    out = tmp_path / "data"
    folder = minutes._minutes_dir(source.resolve(), "case", out, minutes._digest_file(source))
    chunk_dir = folder / "구간"
    chunk_dir.mkdir(parents=True)
    (chunk_dir / "001-1.json").write_text(json.dumps([{
        "kind": "\uC815\uD568", "content": "unverified candidate", "quote": "not present", "time": "00:01:00"
    }]), encoding="utf-8")
    (chunk_dir / "001-2.json").write_text("[]", encoding="utf-8")
    prompts = []

    def delegate(prompt, engine):
        prompts.append(prompt)
        if engine == "codex":
            return json.dumps({"minutes": "# Minutes\n\n## 확인 필요한 것\n- [00:01:00] unverified candidate [확인 필요]", "dropped": []}, ensure_ascii=False)
        return '[{"line":1,"result":"모름","section":"확인 필요한 것","evidence":"00:01:00"}]'

    result = minutes.run(source, name="case", data_root=out, delegate_fn=delegate)
    assert "unverified candidate" in prompts[0]
    assert "verified\": false" in prompts[0]
    assert '"time": ""' in prompts[0]
    assert "[확인 필요]" in (result / "정리본.md").read_text(encoding="utf-8")


def test_oversized_draft_requests_one_shrink_retry(tmp_path: Path):
    source = tmp_path / "transcript.txt"
    source.write_text("[00:01:00] transcript line\n", encoding="utf-8")
    out = tmp_path / "data"
    folder = minutes._minutes_dir(source.resolve(), "case", out, minutes._digest_file(source))
    chunk_dir = folder / "구간"
    chunk_dir.mkdir(parents=True)
    (chunk_dir / "001-1.json").write_text("[]", encoding="utf-8")
    (chunk_dir / "001-2.json").write_text("[]", encoding="utf-8")
    merge_calls = []

    def delegate(prompt, engine):
        if engine == "codex" and '"unclear"' in prompt:
            return json.dumps({"minutes": "", "unclear": []}, ensure_ascii=False)
        if engine == "codex":
            merge_calls.append(prompt)
            body = "x" * 2501 if len(merge_calls) == 1 else "# Minutes\n\n- [00:01:00] concise"
            return json.dumps({"minutes": body, "dropped": [], "dropped_ids": []}, ensure_ascii=False)
        return "[]"

    minutes.run(source, name="case", data_root=out, delegate_fn=delegate)
    assert len(merge_calls) == 2
    assert "반드시 2,500자 이하" in merge_calls[1]
