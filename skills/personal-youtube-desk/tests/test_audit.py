from pathlib import Path
import importlib.util
import os
from unittest.mock import patch

_spec = importlib.util.spec_from_file_location("youtube_desk_audit", Path(__file__).parents[1] / "audit.py")
audit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(audit)


def test_listing_parser_and_missing_number_detection():
    assert audit.video_folders("차례\tid\t제목\n1\tabcdefghijk\t제목 A\n") == [("abcdefghijk", "제목 A")]
    assert audit.find_missing_numbers(["1", "2", "3"], ["1", "3"]) == ["2"]
    assert audit.find_missing_numbers(["1", "2"], ["1", "1", "2"]) == ["1"]
    expected = [str(n) for n in range(1, 22)]
    actual = [str(n) for n in range(1, 11)] + [str(n) for n in range(12, 22)]
    assert audit.missing_batches(expected, actual) == [[str(n) for n in range(11, 21)]]


def test_real_citation_validator_rejects_wrong_line_and_accepts_exact_line(tmp_path):
    source = tmp_path / "source.txt"
    source.write_text("첫 줄 근거\n둘째 줄 실제 원문\n", encoding="utf-8")
    bad = f"1. 있음 — source.txt:1 | \"둘째 줄 실제 원문\""
    with patch.object(audit, "ROOT", tmp_path):
        errors = audit.citation_errors(bad)
    assert errors and "실제 줄 2" in errors[0]


def test_citation_on_adjacent_line_is_rejected_with_true_line(tmp_path):
    source = tmp_path / "candidate.txt"
    source.write_text("앞 문장\n원문은 이 줄에만 있음\n", encoding="utf-8")
    text = '1. 있음 — candidate.txt:1 | "원문은 이 줄에만 있음"'
    with patch.object(audit, "ROOT", tmp_path):
        errors = audit.citation_errors(text)
    assert "candidate.txt:1" in errors[0]
    assert "실제 줄 2" in errors[0]


def test_valid_part_checks_actual_artifact(tmp_path):
    part = tmp_path / "part.md"
    assert not audit.valid_part(part, "abcdefghijk")[0]
    part.write_text("1. [01:20] 파일 저장 — 반복을 줄임 — ‘저장합니다’ — 검색어: 파일, 저장\n", encoding="utf-8")
    assert audit.valid_part(part, "abcdefghijk")[0]


def test_check_is_read_only_and_reports_missing_stage(tmp_path):
    (tmp_path / "1-목록.md").write_text("새 영상 없음", encoding="utf-8")
    before = set(p.name for p in tmp_path.iterdir())
    assert audit.cmd_check(tmp_path) == 2
    assert set(p.name for p in tmp_path.iterdir()) == before


def test_passing_stage_clears_failure_reason(capsys, tmp_path):
    (tmp_path / "3-대조.md").write_text("1. 판정: 있음 | skills/a.md:1 \"있다\" | 동작 증거: 확인 | 그만둔 기록: 없음\n", encoding="utf-8")
    with patch.object(audit, "citation_errors", return_value=[]):
        assert audit.cmd_check(tmp_path) == 2
    line = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("합격 · 3-대조.md"))
    assert line == "합격 · 3-대조.md"


def test_other_passing_stages_have_no_failure_reason(tmp_path):
    (tmp_path / "3-대조.md").write_text("1. 판정: 있음 | skills/a.md:1 \"있다\" | 동작 증거: 확인 | 그만둔 기록: 없음\n", encoding="utf-8")
    (tmp_path / "4-클로드웹.md").write_text("1 [00:10] 본 항목. 답끝-AUDIT", encoding="utf-8")
    (tmp_path / "5-제안.md").write_text("제안 1. 변경 — 근거: 1번 — 담당: desk — 작게: 한 곳 — 우리가 나은 점: 시험 가능", encoding="utf-8")
    for name in ("1-목록.md", "2-뽑은것.md"):
        (tmp_path / name).write_text("자료", encoding="utf-8")
    (tmp_path / "6-배운것.md").write_text("있음", encoding="utf-8")
    with patch.object(audit, "citation_errors", return_value=[]):
        assert audit.valid_stage(tmp_path, "4-클로드웹.md") == (True, "")
        assert audit.valid_stage(tmp_path, "5-제안.md") == (True, "")
        assert audit.valid_stage(tmp_path, "6-배운것.md") == (True, "")


def test_claude_answer_must_name_video_item_and_time_and_must_not_say_unseen(tmp_path):
    (tmp_path / "3-대조.md").write_text("1. 판정: 일부 | skills/a.md:1 \"있다\" | 동작 증거: 확인 | 그만둔 기록: 없음\n", encoding="utf-8")
    answer = tmp_path / "4-클로드웹.md"
    answer.write_text("5 [1:19] 영상에서 한 일. 답끝-AUDIT", encoding="utf-8")
    assert audit.valid_stage(tmp_path, "4-클로드웹.md") == (True, "")
    answer.write_text("영상은 못 봤다. 답끝-AUDIT 1", encoding="utf-8")
    assert not audit.valid_stage(tmp_path, "4-클로드웹.md")[0]


def test_video_attachment_keeps_every_item_and_joins_our_judgment():
    extracted = ('1. [00:10] 코드를 고침 — 오류를 줄임 — "고쳤습니다" — 검색어: 코드, 오류\n'
                 '2. [01:20] 문서를 저장 — 보존하려고 — "저장했어요" — 검색어: 문서, 저장\n')
    compared = ('1. 판정: 일부 | skills/a.md:9 "고쳤습니다" | 동작 증거: 있음 | 그만둔 기록: 없음\n'
                '2. 판정: 못 찾음 | 후보 0건 | 동작 증거: 없음 | 그만둔 기록: 없음\n')
    attachment = audit.build_video_attachment(extracted, compared)
    assert "1. [00:10]" in attachment and "2. [01:20]" in attachment
    assert "우리 판정: 일부 · skills/a.md:9" in attachment
    assert "우리 판정: 못 찾음 · 근거 파일:줄 없음" in attachment


def test_idle_selection_excludes_workers_and_specified_worker():
    output = "### 깃허브 — 놀고 있는 3: 178(닫힘), 177(닫힘), 188(닫힘)"
    assert audit.parse_idle(output, exclude={"178", "188"}) == "177"
    assert audit.parse_idle(output, specified="178", exclude={"178"}) == ""


def test_saved_exclusion_is_reused_when_resuming(tmp_path):
    import json
    out = tmp_path
    vid = "abcdefghijk"
    listing = f"1 {vid} Example\n"
    (out / "run.json").write_text(json.dumps({"query": "saved", "top": 1, "exclude": ["178", "188"], "listing": listing}), encoding="utf-8")
    folder = out / "video"; folder.mkdir()
    (folder / "auto.txt").write_text("[00:00] words", encoding="utf-8")
    parts = out / "parts"; parts.mkdir()
    (parts / f"2-{vid}.md").write_text('1. [00:00] words — saved — "words" — 검색어: words, saved\n', encoding="utf-8")
    with patch.object(audit, "saved_folder", return_value=folder), patch.object(audit, "gemini_missing", return_value="빠진 것 찾기: 추가 없음"), patch.object(audit, "continue_after_extract", return_value=0) as continue_run:
        assert audit.run(None, out, 6, None) == 0
    continue_run.assert_called_once_with(out, [(vid, "Example")], None, {"178", "188"})


def test_existing_send_checkpoint_waits_without_sending_again(tmp_path):
    (tmp_path / "send.json").write_text('{"worker":"172","status":"보내는 중"}', encoding="utf-8")
    with patch.object(audit, "wait_claude", return_value=4) as wait, patch.object(audit, "foreman") as foreman:
        assert audit.claude_round(tmp_path, "172", tmp_path / "draft.txt", "title") == 4
    wait.assert_called_once_with(tmp_path, "172")
    foreman.assert_not_called()


def test_send_output_waiting_marker_is_treated_as_sent_checkpoint(tmp_path):
    draft = tmp_path / "draft.txt"
    draft.write_text("질문", encoding="utf-8")
    with patch.object(audit, "foreman", side_effect=[type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})(), type("R", (), {"returncode": 0, "stdout": "⏳ 매니저가 손을 뗄 때까지 기다리는 중", "stderr": ""})()]), patch.object(audit, "wait_claude", return_value=4) as wait:
        assert audit.claude_round(tmp_path, "172", draft, "title") == 4
    wait.assert_called_once_with(tmp_path, "172")
    assert '"status": "보내는 중"' in (tmp_path / "send.json").read_text(encoding="utf-8")


def test_user_prompt_end_marker_is_not_mistaken_for_claude_answer():
    assert not audit.has_final_answer("--- user 12:00\n끝에 답끝-AUDIT 를 붙여 주세요")
    assert audit.has_final_answer("--- user 12:00\n질문\n--- assistant 12:01\n답끝-AUDIT")


def test_claude_draft_is_under_manager_limit_and_counts_omissions():
    text = "\n".join(f"{n}. 있음 — " + "가" * 100 for n in range(50))
    draft = audit.build_claude_draft(text)
    assert len(draft) <= 3300
    assert "넘쳐서 뺀 개수: 0" not in draft
    assert "있음" in draft


def test_zero_exit_without_output_fails_file_validation():
    # delegate의 종료 0은 산출물 합격이 아니다. 실제 파일 검사 함수가 불합격시킨다.
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        assert audit.valid_stage(out, "5-제안.md")[0] is False


def test_busy_worker_selection_skips_conflict_and_returns_none():
    output = "### 깃허브 — 놀고 있는 2: 177 ⚔충돌, 179(닫힘)"
    assert audit.parse_idle(output) == "179"
    assert audit.parse_idle("### 깃허브 — 놀고 있는 1: 177 ⚔충돌") == ""


def test_existing_earlier_file_is_revalidated_from_real_contents(tmp_path):
    (tmp_path / "3-대조.md").write_text("placeholder", encoding="utf-8")
    assert audit.valid_stage(tmp_path, "3-대조.md")[0] is False
    (tmp_path / "3-대조.md").unlink()
    assert audit.valid_stage(tmp_path, "3-대조.md")[0] is False


def test_deleted_listing_is_restored_from_saved_stage_input(tmp_path):
    text = "정렬: 직접\n차례\tid\t제목\n1\tabcdefghijk\t제목 A\n"
    (tmp_path / "run.json").write_text('{"query":"목록","top":6,"listing":' + __import__("json").dumps(text, ensure_ascii=False) + "}", encoding="utf-8")
    assert audit.restore_listing(tmp_path)
    assert (tmp_path / "1-목록.md").read_text(encoding="utf-8") == text


def test_second_run_sees_existing_lock_and_returns_five(tmp_path):
    (tmp_path / ".audit.lock").write_text(str(os.getpid()), encoding="utf-8")
    assert audit.run(None, tmp_path, 6, None) == 5


def test_stale_lock_is_cleared_to_allow_resume(tmp_path):
    (tmp_path / ".audit.lock").write_text("99999999", encoding="utf-8")
    assert audit.run(None, tmp_path, 6, None) == 2  # no cached listing, but lock was reclaimed
    assert not (tmp_path / ".audit.lock").exists()


def test_delegate_success_without_file_is_still_stage_failure(tmp_path):
    # Mock only the outside delegate process; real artifact inspection stays in use.
    completed = type("R", (), {"returncode": 0, "stdout": "3분 타이머 걸었습니다", "stderr": ""})()
    with patch.object(audit, "run_process", return_value=completed):
        assert audit.call_delegate(tmp_path, "5-제안.md", [], "제안") == 0
    assert audit.valid_stage(tmp_path, "5-제안.md")[0] is False


def test_agent_missing_number_retries_only_that_ten_item_chunk(tmp_path):
    calls = []
    def fake_call(out, target, _sources, _instruction, retry=""):
        calls.append((target, retry))
        Path(out, target).parent.mkdir(parents=True, exist_ok=True)
        Path(out, target).write_text("number 11 is missing", encoding="utf-8")
        return 0
    with patch.object(audit, "call_delegate", side_effect=fake_call):
        rc = audit.delegate_until_valid(tmp_path, "parts/compare-11-20.md", [], "only these numbers", "대조", lambda: (False, "빠진 번호: 11"))
    assert rc == 2
    assert len(calls) == 2
    assert "빠진 번호: 11" in calls[1][1]


def test_valid_completed_chunk_is_not_called_again(tmp_path):
    with patch.object(audit, "call_delegate") as call:
        assert audit.delegate_until_valid(tmp_path, "parts/compare-1-10.md", [], "", "대조", lambda: (True, "")) == 0
    call.assert_not_called()

from unittest.mock import Mock


def test_candidate_file_is_not_used_as_citation_source(tmp_path):
    source = tmp_path / "tracked.md"
    source.write_text("정확한 저장소 근거\n", encoding="utf-8")
    candidate = tmp_path / "후보.txt"
    candidate.write_text("1\ttracked.md:1 | 정확한 저장소 근거\n", encoding="utf-8")
    text = '1. 판정: 있음 | tracked.md:1 "정확한 저장소 근거" | 동작 증거: 있음 | 그만둔 기록: 없음'
    with patch.object(audit, "ROOT", tmp_path):
        assert audit.citation_errors(text, candidate) == []
        compare = tmp_path / "compare.md"
        compare.write_text(text, encoding="utf-8")
        assert audit.compare_chunk_valid(compare, ["1"], candidate)[0]


def test_real_repository_citation_with_candidate_is_accepted(tmp_path):
    source = audit.ROOT / "skills/personal-youtube-desk/SKILL.md"
    lines = source.read_text(encoding="utf-8").splitlines()
    line_no = next(i for i, line in enumerate(lines, 1) if "결과가 놓이는 곳" in line)
    quote = "결과가 놓이는 곳"
    out = tmp_path
    (out / "후보.txt").write_text(f"1\tskills/personal-youtube-desk/SKILL.md:{line_no} | {lines[line_no-1]}\n", encoding="utf-8")
    (out / "3-대조.md").write_text(f'1. 판정: 있음 | skills/personal-youtube-desk/SKILL.md:{line_no} "{quote}" | 동작 증거: 기록 | 그만둔 기록: 없음\n', encoding="utf-8")
    assert audit.valid_stage(out, "3-대조.md")[0]
    assert audit.compare_chunk_valid(out / "3-대조.md", ["1"], out / "후보.txt")[0]


def test_present_label_without_readable_citation_fails_and_uses_label_column(tmp_path):
    (tmp_path / "후보.txt").write_text("1\t0건\n", encoding="utf-8")
    compare = tmp_path / "3-대조.md"
    compare.write_text("1. 판정: 있음 | 설명: 없음 | 동작 증거: 기록 | 그만둔 기록: 없음\n", encoding="utf-8")
    with patch.object(audit, "ROOT", tmp_path):
        assert not audit.valid_stage(tmp_path, "3-대조.md")[0]
        assert not audit.compare_chunk_valid(compare, ["1"], tmp_path / "후보.txt")[0]


def test_wrong_citation_number_reports_actual_source_line(tmp_path):
    (tmp_path / "tracked.md").write_text("first\nquote is here\n", encoding="utf-8")
    text = '1. 판정: 있음 | tracked.md:1 "quote is here"'
    with patch.object(audit, "ROOT", tmp_path):
        errors = audit.citation_errors(text)
    assert errors and "실제 줄 2" in errors[0]


def test_all_candidate_lines_are_in_chunk_input(tmp_path):
    out = tmp_path
    (out / "parts").mkdir()
    (out / "2-뽑은것.md").write_text("1. 있음 아이템\n", encoding="utf-8")
    (out / "후보.txt").write_text("1\ttracked.md:1 | first\ntracked.md:2 | second\n", encoding="utf-8")
    # Exercise the chunk builder without entering later stages.
    with patch.object(audit, "valid_stage", side_effect=lambda _out, name: (name != "3-대조.md", "missing")), patch.object(audit, "ROOT", out), patch.object(audit, "delegate_until_valid", return_value=2):
        audit.continue_after_extract(out, [], "178")
    chunk = next((out / "parts").glob("candidates-*.txt"))
    assert "tracked.md:1" in chunk.read_text(encoding="utf-8")
    assert "tracked.md:2" in chunk.read_text(encoding="utf-8")


def test_candidate_search_uses_two_terms_once_and_git_tracked_paths(tmp_path):
    files = {"skills/a/SKILL.md": "alpha beta\nalpha only\n", "skills/a/KNOWHOW.md": "alpha beta\n", "skills/a/ISSUES.md": "beta alpha\n", "docs/x.md": "alpha beta\n", "tools/a.py": "alpha beta\n", "src/a.py": "alpha beta\n", "ignored.txt": "alpha beta\n"}
    for rel, content in files.items():
        p = tmp_path / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content, encoding="utf-8")
    out = tmp_path / "out"; out.mkdir(); (out / "2-뽑은것.md").write_text("1. alpha beta — 검색어: alpha, beta\n", encoding="utf-8")
    tracked = "\n".join(k for k in files if k != "ignored.txt")
    with patch.object(audit, "ROOT", tmp_path), patch.object(audit, "run_process", return_value=type("R", (), {"returncode": 0, "stdout": tracked, "stderr": ""})()), patch.object(audit, "valid_stage", side_effect=lambda _o,n: (n != "3-대조.md", "bad")), patch.object(audit, "delegate_until_valid", return_value=2):
        audit.continue_after_extract(out, [], "178")
    result = (out / "후보.txt").read_text(encoding="utf-8")
    assert "ignored.txt" not in result
    assert result.index("alpha beta") < result.index("alpha only")
    for section in ("SKILL.md", "KNOWHOW.md", "ISSUES.md", "docs/", "tools/"):
        assert section in result


def test_resume_checkpoint_worker_overrides_idle_and_does_not_send(tmp_path):
    (tmp_path / "send.json").write_text('{"worker":"178","status":"보내는 중"}', encoding="utf-8")
    with patch.object(audit, "foreman") as foreman, patch.object(audit, "wait_claude", return_value=4) as wait:
        assert audit.claude_round(tmp_path, "162", tmp_path / "draft.txt", "title") == 4
    wait.assert_called_once_with(tmp_path, "178")
    foreman.assert_not_called()


def test_claude_question_includes_design_prompt_all_topics():
    draft = audit.build_claude_draft("1. 판정: 있음 | 알맞은 항목")
    for phrase in ("비슷할수록 자세히", "어느 쪽이 왜 나은가", "무료 모델", "프로그램에 넘길까", "이슈 번호", "겪은 적 없음"):
        assert phrase in draft


def test_answer_validation_requires_sent_number_with_video_timestamp():
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        (out / "3-대조.md").write_text("42. 판정: 있음 | item\n", encoding="utf-8")
        (out / "4-클로드웹.md").write_text("assistant\n답끝-AUDIT\n42 [1:20] 이 번호를 검토했습니다", encoding="utf-8")
        assert audit.valid_stage(out, "4-클로드웹.md")[0]


def test_part_validator_checks_transcript_time_and_full_row(tmp_path):
    transcript = tmp_path / "auto.txt"
    transcript.write_text("## 0:00 Start\n[0:00] sample transcript about a real harness process.\n[1:20] nearby exact phrase is present here.\n## 4:00 End\n[4:00] far away transcript phrase.\n", encoding="utf-8")
    path = tmp_path / "part.md"
    path.write_text('1. [01:15] process action — reason — "nearby exact phrase is present" — 검색어: harness, process\n', encoding="utf-8")
    assert audit.valid_part(path, "abcdefghijk", [transcript])[0]
    path.write_text('1. [01:15] process action — reason — "far away transcript phrase" — 검색어: harness, process\n', encoding="utf-8")
    assert not audit.valid_part(path, "abcdefghijk", [transcript])[0]
    (tmp_path / "info.json").write_text('{"duration":60}', encoding="utf-8")
    path.write_text('1. [01:15] process action — reason — "nearby exact phrase is present" — 검색어: harness, process\n', encoding="utf-8")
    assert not audit.valid_part(path, "abcdefghijk", [transcript])[0]


def test_part_validator_accepts_hour_timestamp_and_quote_across_adjacent_lines(tmp_path):
    transcript = tmp_path / "auto.txt"
    transcript.write_text("[1:02:03] opening words across\n[1:02:20] neighboring caption lines here\n", encoding="utf-8")
    (tmp_path / "info.json").write_text('{"duration":4000}', encoding="utf-8")
    part = tmp_path / "part.md"
    part.write_text('1. [1:02:03] workflow starts — split caption phrase — "opening words across neighboring caption" — 검색어: workflow, caption\n', encoding="utf-8")
    assert audit.valid_part(part, "abcdefghijk", [transcript]) == (True, "")


def test_part_validator_reports_every_failed_number(tmp_path):
    transcript = tmp_path / "auto.txt"
    transcript.write_text("[0:00] valid phrase exists here\n", encoding="utf-8")
    part = tmp_path / "part.md"
    part.write_text('1. [00:00] step — reason — "valid phrase exists" — 검색어: valid, phrase\n2. [00:10] step — reason — "missing second phrase" — 검색어: second, phrase\n3. [00:20] step — reason — "missing third phrase" — 검색어: third, phrase\n', encoding="utf-8")
    ok, why = audit.valid_part(part, "abcdefghijk", [transcript])
    assert not ok
    assert "2번:" in why and "3번:" in why


def test_worker_prompt_examples_are_stage_specific_and_retry_preserves_good_rows(tmp_path):
    source = tmp_path / "auto.txt"
    source.write_text("[0:00] transcript quote appears here\n", encoding="utf-8")
    old = tmp_path / "parts/2-abcdefghijk.md"
    old.parent.mkdir()
    old.write_text('1. good line kept\n2. bad line\n', encoding="utf-8")
    extract = audit.worker_prompt(tmp_path, "parts/2-abcdefghijk.md", [source], "뽑기")
    compare = audit.worker_prompt(tmp_path, "parts/compare-1-2.md", [tmp_path / "후보.txt"], "대조")
    proposal = audit.worker_prompt(tmp_path, "5-제안.md", [], "제안")
    assert '"' in extract.read_text(encoding="utf-8") and "검색어:" in extract.read_text(encoding="utf-8")
    assert "판정: 있음" in compare.read_text(encoding="utf-8")
    assert "담당:" in proposal.read_text(encoding="utf-8")
    extract_sample = extract.read_text(encoding="utf-8").split("줄 모양과 채워진 보기:\n", 1)[1].split("\n규칙:", 1)[0]
    sample_file = tmp_path / "sample.md"
    sample_file.write_text(extract_sample, encoding="utf-8")
    assert audit.validate_part_against_sources(sample_file, [source])[0]
    retry = audit.worker_prompt(tmp_path, "parts/2-abcdefghijk.md", [source], "뽑기", "2번: 원문 누락; 3번: 시간 초과")
    prompt = retry.read_text(encoding="utf-8")
    assert "2번: 원문 누락; 3번: 시간 초과" in prompt
    assert "합격한 줄은 글자 하나도 바꾸지 말고 유지" in prompt
    assert "1. good line kept" in prompt


def test_actual_saved_transcript_sample_shape_is_accepted():
    folder = next(Path(r"C:\Users\lee21\Documents\영상요약").glob("*I2K81s0OQto"))
    transcript = folder / "auto.txt"
    line = next(line for line in transcript.read_text(encoding="utf-8").splitlines() if line.startswith("[0:00]"))
    quote = "A lot of people are banking on 2026"
    assert quote in line
    part = folder / "pytest-part-sample.md"
    try:
        part.write_text(f'1. [00:00] workflow audit — reliability matters — "{quote}" — 검색어: workflow, reliability\n', encoding="utf-8")
        assert audit.valid_part(part, "I2K81s0OQto", [transcript])[0]
    finally:
        part.unlink(missing_ok=True)


def test_compare_stage_does_not_require_worker_before_needed(tmp_path):
    out = tmp_path
    for name, content in {"1-목록.md":"1 abcdefghijk title\n", "2-뽑은것.md":"1. item\n", "후보.txt":"1\t0건\n"}.items():
        (out/name).write_text(content, encoding="utf-8")
    with patch.object(audit, "foreman", return_value=type("R", (), {"stdout":"", "stderr":"", "returncode":0})()) as foreman, patch.object(audit, "valid_stage", side_effect=lambda _o,n: (n != "3-대조.md", "bad")):
        audit.continue_after_extract(out, [("abcdefghijk", "title")], None)
    assert all(call.args[1] != "idle" for call in foreman.call_args_list)


def test_hundred_candidate_searches_finish_under_one_minute():
    import time
    items = [(str(n), "실제 근거 검색어: 저장소, 작업자") for n in range(1, 101)]
    started = time.monotonic()
    found = audit.candidate_search(items)
    elapsed = time.monotonic() - started
    assert len(found) == 100
    assert elapsed < 60


def test_one_run_finishes_and_second_run_does_not_send_again(tmp_path, capsys):
    import json
    import subprocess
    vid = "abcdefghijk"
    folder = tmp_path / "video"; folder.mkdir()
    transcript = folder / "auto.txt"
    transcript.write_text("[0:00] exact real words for the workflow transcript here.\n", encoding="utf-8")
    (folder / "info.json").write_text('{"duration":120}', encoding="utf-8")
    out = tmp_path / "out"; out.mkdir()
    (out / "1-목록.md").write_text(f"1 {vid} Sample video\n", encoding="utf-8")
    (out / "parts").mkdir()
    (out / f"parts/2-{vid}.md").write_text('1. [00:00] workflow process — reliability — "exact real words for the workflow" — 검색어: workflow, reliability\n', encoding="utf-8")
    source = audit.ROOT / "skills/personal-youtube-desk/SKILL.md"
    source_line = next(i for i, line in enumerate(source.read_text(encoding="utf-8").splitlines(), 1) if "결과가 놓이는 곳" in line)
    source_text = source.read_text(encoding="utf-8").splitlines()[source_line - 1]
    (out / "후보.txt").write_text(f"1\tskills/personal-youtube-desk/SKILL.md:{source_line} | {source_text}\n", encoding="utf-8")
    calls = {"send": 0}

    def outside(args, **kwargs):
        if "delegate.py" in str(args[1]):
            prompt_path = Path(args[args.index("--prompt-file") + 1])
            prompt = prompt_path.read_text(encoding="utf-8")
            target_line = next(line for line in prompt.splitlines() if line.startswith("쓸 파일 하나(절대 경로):"))
            target = Path(target_line.split(":", 1)[1].strip())
            if "compare-" in target.name:
                body = f'1. 판정: 있음 | skills/personal-youtube-desk/SKILL.md:{source_line} "결과가 놓이는 곳" | 동작 증거: 있음 | 그만둔 기록: 없음\n'
            else:
                body = "제안 없음\n까닭: 추가 제안 없음\n"
            target.parent.mkdir(parents=True, exist_ok=True); target.write_text(body, encoding="utf-8")
            return type("R", (), {"returncode":0,"stdout":"","stderr":""})()
        return type("R", (), {"returncode":0,"stdout":"","stderr":""})()

    def fake_foreman(_out, command, args):
        if command == "send": calls["send"] += 1; return type("R", (), {"returncode":0,"stdout":"✉ 보냈습니다","stderr":""})()
        if command == "chat": return type("R", (), {"returncode":0,"stdout":"--- assistant 12:00\n1 [00:00] 검토 번호\n답끝-AUDIT","stderr":""})()
        return type("R", (), {"returncode":0,"stdout":"","stderr":""})()

    with patch.object(audit, "saved_folder", return_value=folder), patch.object(audit, "gemini_missing", return_value="빠진 것 찾기: 추가 없음"), patch.object(audit, "run_process", side_effect=outside), patch.object(audit, "foreman", side_effect=fake_foreman):
        assert audit.run(None, out, 6, "178") == 0
        assert audit.run(None, out, 6, None) == 0
    assert "이미 완료" in capsys.readouterr().out
    assert calls["send"] == 1
    assert (out / "6-배운것.md").is_file()


def test_default_output_skips_completed_folder_and_uses_next_name(tmp_path):
    first = tmp_path / "audit-2026-12-27"
    first.mkdir()
    (first / "run.json").write_text('{"query":"같은 부탁"}', encoding="utf-8")
    (first / "completed.json").write_text("{}", encoding="utf-8")
    assert audit.default_output(tmp_path, "같은 부탁", "2026-12-27") == tmp_path / "audit-2026-12-27-2"


def test_default_output_resumes_matching_incomplete_run(tmp_path):
    first = tmp_path / "audit-2026-12-27"
    first.mkdir()
    (first / "run.json").write_text('{"query":"같은 부탁"}', encoding="utf-8")
    assert audit.default_output(tmp_path, "같은 부탁", "2026-12-27") == first


def test_default_output_skips_legacy_folder_without_run_json(tmp_path):
    legacy = tmp_path / "audit-2026-12-27"
    legacy.mkdir()
    assert audit.default_output(tmp_path, "새 부탁", "2026-12-27") == tmp_path / "audit-2026-12-27-2"


def test_run_cli_defaults_to_one_and_prints_selected_folder(tmp_path, capsys):
    with patch.object(audit, "run", return_value=0) as run:
        assert audit.main(["run", "말 그대로", "--out", str(tmp_path)]) == 0
    assert run.call_args.args[2] == 1
    assert capsys.readouterr().out.splitlines()[0] == f"결과 폴더: {tmp_path}"
