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


def test_review_accounts_for_unstamped_and_bold_timestamp_bullets_and_coalesces_headings():
    draft = "# 회의 정리\n\n## 더 논의할 것\n- **00:02:10 의견이 갈렸다**\n## 더 논의할 것\n- 안건을 더 살펴보기로 했다 [확인 필요] [확인 필요]\n"
    normalized = minutes._normalize_draft(draft)
    rows = minutes._timed_rows(normalized)
    assert len(rows) == 2
    final, report = minutes._apply_review(
        normalized,
        '[{"line":1,"result":"맞음","section":"더 논의할 것"},{"line":2,"result":"모름","section":"확인 필요한 것"}]')
    assert final.count("## 더 논의할 것") == 1
    assert final.count("- [") == 2
    assert "[시각 확인 필요]" in final
    assert final.count("[확인 필요]") == 1
    assert "## 확인 필요한 것" not in final
    assert "## 뺀 줄" in report


def test_line_accounting_failure_is_fatal():
    with pytest.raises(ValueError, match="초안 글머리 줄 수 불일치"):
        minutes._assert_line_accounting(3, 1, 1)


def test_no_decisions_gets_explicit_marker():
    result = minutes._ensure_no_decision("# 회의 정리\n\n## 더 논의할 것\n- [00:01:00] 여러 의견이 나왔다.\n")
    assert "## 정한 것\n- 정한 것 없음" in result


def test_no_decisions_marker_is_restored_if_review_removes_it():
    draft = minutes._ensure_no_decision("# 회의 정리\n")
    final, _ = minutes._apply_review(
        draft,
        '[{"line":1,"result":"틀림","fix":"","section":"정한 것"}]')
    assert "## 정한 것\n- 정한 것 없음" in final


def test_rejected_only_decision_candidate_becomes_no_decision_marker_without_losing_a_line():
    draft = "# 회의 정리\n\n## 정한 것\n- [00:01:00] 정한 내용이 있다고 잘못 적혔다.\n"
    final, report = minutes._apply_review(
        draft,
        '[{"line":1,"result":"틀림","fix":"","section":"정한 것"}]')
    assert "## 정한 것\n- 정한 것 없음" in final
    assert "점검에서 틀림으로 판정되어 제외" in report
    assert len(minutes._timed_rows(draft)) == sum(
        1 for line in final.splitlines() if line.startswith("- "))


def test_uncertain_opinion_stays_in_discussion_not_confirmation():
    draft = "# 회의 정리\n\n## 더 논의할 것\n- [00:01:00] 의견이 나뉘었다.\n"
    final, _ = minutes._apply_review(
        draft,
        '[{"line":1,"result":"모름","section":"확인 필요한 것"}]')
    assert "## 더 논의할 것" in final
    assert "## 확인 필요한 것" not in final


def test_many_discussion_topics_are_combined_without_dropping_the_last_one():
    draft = "# 회의 정리\n\n## 정한 것\n- [00:01:00] decision\n\n## 더 논의할 것\n" + "\n".join(
        f"- [00:02:{i:02}] topic {i}" for i in range(9))
    def combine(prompt, engine):
        assert "topic 8" in prompt
        return '{"minutes":"- [00:02:00] topics 0-4 [번호:1,2,3,4,5]\\n- [00:02:05] topics 5-8 [번호:6,7,8,9]"}'
    combined = minutes._compress_discussion(draft, combine, "test")
    assert "decision" in combined
    assert "topics 5-8" in combined
    assert combined.count("- [") == 3


def test_ten_discussion_items_combine_to_eight_and_report_mapping():
    draft = "## 더 논의할 것\n" + "\n".join(f"- [00:02:{i:02}] item {i}" for i in range(10))
    report = []
    def combine(prompt, engine):
        return '{"minutes":"- [00:02:00] items 0-1 [번호:1,2]\\n- [00:02:02] item 2 [번호:3]\\n- [00:02:03] item 3 [번호:4]\\n- [00:02:04] item 4 [번호:5]\\n- [00:02:05] item 5 [번호:6]\\n- [00:02:06] item 6 [번호:7]\\n- [00:02:07] item 7 [번호:8]\\n- [00:02:08] items 8-9 [번호:9,10]"}'
    result = minutes._compress_discussion(draft, combine, "test", report)
    assert result.count("- [") == 8
    assert "items 8-9" in result
    assert report


def test_missing_compression_number_retries_then_pastes_original_line():
    entries = [f"- [00:02:{i:02}] source {i}" for i in range(1, 11)]
    calls = []
    def combine(prompt, engine):
        calls.append(prompt)
        return '{"minutes":"- merged [번호:1,2]"}'
    result = minutes._compress_discussion("## 더 논의할 것\n" + "\n".join(entries), combine, "test")
    lines = [line for line in result.splitlines() if line.startswith("- ")]
    assert len(calls) == 2
    assert len(lines) == 9
    assert any("source 10" in line for line in lines)
    assert len([line for line in minutes._cap_sections(result).splitlines() if line.startswith("- ")]) == 9


def test_oversized_compression_uses_ids_and_keeps_all_bullets():
    draft = "## 더 논의할 것\n- " + "가" * 2600 + "\n- [00:01:00] keep this\n"
    def compact(prompt, engine):
        assert "[1]" in prompt and "[2]" in prompt
        return '{"minutes":"- short version [번호:1,2]"}'
    report = []
    result = minutes._compress_all(draft, compact, "test", report)
    assert len(result) < 2500
    assert "keep this" not in result
    assert report


def test_shared_match_searches_minutes_subfolder(tmp_path: Path):
    root = tmp_path / "shared"
    folder = root / "minutes" / "case"
    folder.mkdir(parents=True)
    (folder / "source.sha256").write_text("digest\n", encoding="utf-8")
    (folder / "전사.txt").write_text("transcript", encoding="utf-8")
    assert minutes._shared_match(root, "digest") == folder


def test_transcript_is_published_before_summary_completion(tmp_path: Path):
    root = tmp_path / "shared"
    root.mkdir()
    (root / "README.txt").write_text("shared", encoding="utf-8")
    local = tmp_path / "local" / "minutes" / "case"
    local.mkdir(parents=True)
    (local / "전사.txt").write_text("transcript", encoding="utf-8")
    minutes._publish_transcript(root, local, "digest")
    published = root / "minutes" / "case"
    assert (published / "전사.txt").read_text(encoding="utf-8") == "transcript"
    assert (published / "source.sha256").read_text(encoding="utf-8").strip() == "digest"
    assert not (published / "정리본.md").exists()


def test_cap_sections_limits_confirmation_but_keeps_unmerged_discussion():
    draft = "## 확인 필요한 것\n" + "".join(f"- [00:00:{i:02}] confirm\n" for i in range(1, 13))
    draft += "## 정한 것\n- [00:00:07] decision\n## 더 논의할 것\n"
    draft += "".join(f"- [00:00:0{i}] discuss\n" for i in range(1, 10))
    result = minutes._cap_sections(draft)
    assert result.count("confirm") == 10
    assert result.count("decision") == 1
    assert result.count("discuss") == 9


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


def test_oversized_result_returns_all_unaccounted_lines_instead_of_stopping(tmp_path: Path):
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
            if len(merge_calls) == 1:
                body = "# Minutes\n\n## 더 논의할 것\n- [00:01:00] " + "x" * 3100
                return json.dumps({"minutes": body, "dropped": [], "dropped_ids": []}, ensure_ascii=False)
            return "[]"
        return "[]"

    result = minutes.run(source, name="case", data_root=out, delegate_fn=delegate)
    final = (result / "정리본.md").read_text(encoding="utf-8")
    report = (result / "점검.md").read_text(encoding="utf-8")
    assert len(merge_calls) == 9  # 새 독립 작성·합치기·누락 절 검사 호출 포함
    assert len(final) > 3000
    assert "번호가 확인된 줄을 보존" in report


def test_decisions_two_independent_drafts_then_merge_and_resume(tmp_path: Path):
    folder = tmp_path / "2026-12-31-PR350-5차a-전체"
    folder.mkdir()
    (folder / "회의일.txt").write_text("2026-12-29\n", encoding="utf-8")
    (folder / "전사.txt").write_text("[00:01:00] 회의를 시작했다.\n[00:02:00] 다음 회의는 월요일로 정했다.\n", encoding="utf-8")
    calls = []
    complete = "# 임의 제목\n\n" + "\n\n".join(f"## {title}\n- 없음" for title in (
        "이미 정한 것", "말없이 넘어간 것 (사람마다 다르게 알 수 있음)", "뜻이 모인 것", "의견이 갈린 것",
        "이야기만 나오고 안이 없는 것", "먼저 확인하면 결정이 쉬워지는 것"))
    def delegate(prompt, _engine):
        calls.append(prompt)
        return complete
    minutes.ensure_decisions(folder, delegate)
    output = (folder / "결정할 것.md").read_text(encoding="utf-8")
    assert len(calls) == 3
    assert output.startswith("# 결정할 것 (2026-12-29 전체 회의)")
    assert len(list((folder / "결정응답").glob("독립-*.md"))) == 2
    assert "PR350" not in output
    assert "## 먼저 확인하면 결정이 쉬워지는 것" in output
    assert all(title in minutes.DECISION_RULES for title in (
        "이미 정한 것", "말없이 넘어간 것", "뜻이 모인 것", "의견이 갈린 것",
        "이야기만 나오고 안이 없는 것", "먼저 확인하면 결정이 쉬워지는 것"))
    assert "### 안건 이름 (시각)" in minutes.DECISION_RULES
    assert all(f"- {label}:" in minutes.DECISION_RULES for label in (
        "있었던 일", "정해졌다고 볼 만한 점", "아직이라고 볼 만한 점", "확인할 말"))
    assert "<글 A>" in calls[2] and "<글 B>" in calls[2]
    assert "<전사>" in calls[2] and "다음 회의는 월요일로 정했다." in calls[2]


def test_decision_draft_saved_before_interruption_and_reused(tmp_path: Path):
    folder = tmp_path / "meeting"
    folder.mkdir()
    (folder / "전사.txt").write_text("[00:00:01] 시작.\n", encoding="utf-8")
    complete = "# 결정할 것 (날짜 회의)\n\n" + "\n\n".join(f"## {title}\n- 없음" for title in (
        "이미 정한 것", "말없이 넘어간 것 (사람마다 다르게 알 수 있음)", "뜻이 모인 것", "의견이 갈린 것",
        "이야기만 나오고 안이 없는 것", "먼저 확인하면 결정이 쉬워지는 것"))
    first_calls = []
    def interrupted(prompt, _engine):
        first_calls.append(prompt)
        if len(first_calls) == 1:
            return complete
        raise RuntimeError("simulated interruption")
    try:
        minutes.ensure_decisions(folder, interrupted)
    except RuntimeError:
        pass
    assert len(list((folder / "결정응답").glob("독립-*.md"))) == 1
    resumed = []
    minutes.ensure_decisions(folder, lambda prompt, _engine: resumed.append(prompt) or complete)
    assert len(resumed) == 2  # 저장된 독립 초안 하나는 다시 부르지 않는다


def test_missing_decision_section_gets_one_repair_call(tmp_path: Path):
    folder = tmp_path / "meeting"
    folder.mkdir()
    (folder / "전사.txt").write_text("[00:00:01] 시작.\n", encoding="utf-8")
    titles = ("이미 정한 것", "말없이 넘어간 것 (사람마다 다르게 알 수 있음)", "뜻이 모인 것", "의견이 갈린 것",
              "이야기만 나오고 안이 없는 것", "먼저 확인하면 결정이 쉬워지는 것")
    good = "# 임시\n\n" + "\n\n".join(f"## {title}\n- 없음" for title in titles)
    short = "# 임시\n\n" + "\n\n".join(f"## {title}\n- 없음" for title in titles[:-1])
    calls = []
    def delegate(prompt, _engine):
        calls.append(prompt)
        return short if "<글 A>" in prompt and "현재 글:" not in prompt else good
    minutes.ensure_decisions(folder, delegate)
    assert len(calls) == 4
    assert "## 먼저 확인하면 결정이 쉬워지는 것" in (folder / "결정할 것.md").read_text(encoding="utf-8")


def test_delegate_from_pythonw_uses_python_and_hides_child_window(tmp_path: Path, monkeypatch):
    calls = []
    class Result:
        returncode, stdout, stderr = 0, "answer", ""
    def runner(command, **kwargs):
        calls.append((command, kwargs))
        return Result()
    monkeypatch.setattr(minutes.sys, "executable", r"C:\Python313\pythonw.exe")
    monkeypatch.setattr(minutes.skill_env, "data_dir", lambda _skill=None: tmp_path)
    monkeypatch.setattr(minutes.os, "name", "nt")
    assert minutes._delegate("prompt", "codex", runner=runner) == "answer"
    assert calls[0][0][0].endswith("python.exe")
    assert calls[0][1]["creationflags"] == getattr(minutes.subprocess, "CREATE_NO_WINDOW", 0x08000000)


def test_decisions_repairs_time_missing_from_transcript_and_syncs_two_sections(tmp_path: Path):
    folder = tmp_path / "meeting"
    folder.mkdir()
    (folder / "전사.txt").write_text("[00:01:00] 진행자가 월요일로 정했다.\n[00:10:00] 마친다.\n", encoding="utf-8")
    (folder / "정리본.md").write_text(
        "## 정한 것\n- 오래된 정리\n## 말없이 넘어간 것\n- 오래된 침묵\n## 남은 것\n- 유지\n", encoding="utf-8")
    titles = ("이미 정한 것", "말없이 넘어간 것 (사람마다 다르게 알 수 있음)", "뜻이 모인 것", "의견이 갈린 것",
              "이야기만 나오고 안이 없는 것", "먼저 확인하면 결정이 쉬워지는 것")
    invalid = "# 결정할 것 (날짜 회의)\n\n## 이미 정한 것\n- [00:09:00] 잘못된 시각\n\n" + "\n\n".join(f"## {t}\n- 없음" for t in titles[1:])
    valid = invalid.replace("00:09:00", "00:01:00")
    calls = []
    def delegate(prompt, _engine):
        calls.append(prompt)
        if "현재 글" in prompt:
            return valid
        if "<글 A>" in prompt:
            return invalid
        return valid
    minutes.ensure_decisions(folder, delegate)
    result = (folder / "결정할 것.md").read_text(encoding="utf-8")
    assert len(calls) == 4
    assert "[00:01:00]" in result
    assert "[00:09:00]" not in result
    synced = (folder / "정리본.md").read_text(encoding="utf-8")
    assert "[00:01:00]" in synced and "오래된 침묵" not in synced
    assert "## 남은 것\n- 유지" in synced


def test_line_without_reference_never_borrows_another_candidates_time():
    numbered = [{"id": 1, "time": "00:03:00", "verified": True}]
    result = minutes._materialize_candidate_times("- 도서관 여는 시간은 더 이야기하기로 함", numbered)
    assert "00:03:00" not in result
    assert "[시각 확인 필요]" in result
