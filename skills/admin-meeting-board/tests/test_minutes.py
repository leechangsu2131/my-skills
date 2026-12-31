import json
import tempfile
import unittest
import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "minutes.py"
SPEC = importlib.util.spec_from_file_location("admin_meeting_minutes", SCRIPT)
minutes = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(minutes)


class MinutesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "2026-12-29" / "전사.txt"
        self.source.parent.mkdir()
        self.source.write_text("[00:00:08] 말한 사람 1: 협의 일정을 다음 주에 정하겠습니다.\n", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_one_chunk_candidate_merge_review_and_move_section(self):
        calls = []
        def fake(prompt, engine):
            calls.append((prompt, engine))
            if 'JSON 배열만 반환하세요' in prompt:
                return '[{"kind":"정함","content":"협의 일정을 다음 주에 정한다","who":"","when":"다음 주","time":"00:00:08","quote":"말한 사람 1: 협의 일정을 다음 주에 정하겠습니다."}]'
            if '정함·이의 없이 넘어감·할 일 후보' in prompt:
                return '{"minutes":"# 회의 정리\\n\\n## 정한 것\\n- [00:00:08] 협의 일정을 다음 주에 정한다. [후보:1]","used_ids":[1],"dropped_ids":[]}'
            if '미결 후보를 안건별' in prompt:
                return '{"minutes":""}'
            return '[{"line":1,"result":"모름","fix":"","evidence":"00:00:08","section":"확인 필요한 것"}]'
        output = minutes.run(self.source, delegate_fn=fake, data_root=self.root / "out")
        result = (output / "정리본.md").read_text(encoding="utf-8")
        self.assertIn("확인 필요한 것", result)
        self.assertIn("[확인 필요]", result)
        self.assertEqual(10, len(calls))
        self.assertTrue((output / "구간" / "001.json").exists())

    def test_chunk_overlap_keeps_transcript_at_boundaries(self):
        text = "\n".join(f"[{h:02}:{m:02}:00] 말" for h, m in [(0, 0), (0, 12), (0, 13), (0, 24)])
        parts = minutes._chunks(text)
        self.assertEqual(2, len(parts))
        self.assertTrue("00:12:00" in parts[0] and "00:12:00" in parts[1])

    def test_three_timestamp_shapes_canonicalize_to_same_chunks_without_changing_words(self):
        variants = [
            "[00:15] 참석자 1: 같은 발언입니다.\n[12:00] 참석자 2: 마지막 발언입니다.",
            "[00:00:15] 참석자 1: 같은 발언입니다.\n[00:12:00] 참석자 2: 마지막 발언입니다.",
            "[00:00:15] 말한 사람 1: 같은 발언입니다.\n[00:12:00] 말한 사람 2: 마지막 발언입니다.",
        ]
        normalized = [minutes._canonical_transcript(value) for value in variants]
        self.assertEqual(1, len({len(minutes._chunks(value)) for value in normalized}))
        self.assertEqual("[00:00:15] 말한 사람 1: 같은 발언입니다.\n[00:12:00] 말한 사람 2: 마지막 발언입니다.", normalized[0])
        self.assertEqual(normalized[0], normalized[2])

    def test_short_minute_timestamp_becomes_canonical_hour_minute_second(self):
        self.assertEqual("[00:00:15] 말한 사람 1: 그대로 둔 말\n",
                         minutes._canonical_transcript("[00:15] 참석자 1: 그대로 둔 말\n"))
        self.assertEqual("[01:02:03] 말한 사람 2: 한 시간을 넘긴 말",
                         minutes._canonical_transcript("[1:02:03] 참석자 2: 한 시간을 넘긴 말"))

    def test_run_saves_canonical_transcript_without_changing_body_or_edge_lines(self):
        source = self.root / "legacy.txt"
        source_text = "\n[00:15] 참석자 1: 앞 공백 보존 \n[00:20] 참석자 2: 끝 공백 보존  \n\n"
        source.write_text(source_text, encoding="utf-8")
        def fake(prompt, _engine):
            if 'JSON 배열만 반환하세요' in prompt:
                return '[]'
            if '정함·이의 없이 넘어감·할 일 후보' in prompt:
                return '{"minutes":"# 회의 정리","used_ids":[],"dropped_ids":[]}'
            if '미결 후보를 안건별' in prompt:
                return '{"minutes":""}'
            return '[]'
        with patch.object(minutes, "_shared_minutes_root", return_value=None):
            folder = minutes.run(source, name="시험", delegate_fn=fake, data_root=self.root / "run")
        saved = (folder / "전사.txt").read_text(encoding="utf-8")
        self.assertEqual("\n[00:00:15] 말한 사람 1: 앞 공백 보존 \n[00:00:20] 말한 사람 2: 끝 공백 보존  \n\n",
                         saved)

    def test_long_unstamped_transcript_stops_instead_of_silently_using_one_chunk(self):
        with self.assertRaisesRegex(ValueError, "긴 전사"):
            minutes._chunks("글" * 13000)






    def test_saved_chunk_is_reused_after_later_chunk_failure(self):
        long_source = self.root / "long.txt"
        long_source.write_text("\n".join(f"[{m // 3600:02}:{m // 60 % 60:02}:{m % 60:02}] 문장" for m in range(0, 1500, 60)), encoding="utf-8")
        count = {"candidate": 0}
        def interrupted(prompt, engine):
            if 'JSON 배열만 반환하세요' in prompt:
                count["candidate"] += 1
                if count["candidate"] > 1:
                    raise RuntimeError("중간 끊김")
                return '[]'
            raise AssertionError("merge must not run")
        with self.assertRaisesRegex(RuntimeError, "중간 끊김"):
            minutes.run(long_source, delegate_fn=interrupted, data_root=self.root / "resume")
        count["candidate"] = 0
        def resumed(prompt, engine):
            if 'JSON 배열만 반환하세요' in prompt:
                count["candidate"] += 1
                return '[]'
            if '정함·이의 없이 넘어감·할 일 후보' in prompt:
                return '{"minutes":"# 정리","used_ids":[],"dropped_ids":[]}'
            if '미결 후보를 안건별' in prompt:
                return '{"minutes":""}'
            return '[]'
        output = minutes.run(long_source, delegate_fn=resumed, data_root=self.root / "resume")
        self.assertEqual(3, count["candidate"])  # 저장되지 않은 구간 추출 두 번과 끊긴 호출 한 번
        self.assertTrue((output / "구간" / "001.json").exists())

    def test_candidate_quote_is_checked_normalizing_whitespace(self):
        chunk = "[00:00:01] 이  문장 그대로입니다."
        self.assertTrue(minutes._norm("이 문장 그대로입니다.") in minutes._norm(chunk))
        self.assertFalse(minutes._norm("없는 문장") in minutes._norm(chunk))
        self.assertEqual("00:00:01", minutes._quote_time(chunk, "이 문장 그대로입니다."))
        self.assertIsNone(minutes._quote_time(chunk, "없는 문장"))

    def test_candidate_timestamp_is_replaced_with_quote_line_timestamp(self):
        chunk = "[01:10:20] 비 오는 날은 도서관을 열어 두는 쪽으로 정리하겠습니다."
        actual_time = minutes._quote_time(chunk, "비 오는 날은 도서관을 열어 두는 쪽으로 정리하겠습니다.")
        self.assertEqual("01:10:20", actual_time)
        self.assertNotEqual("00:01:53", actual_time)

    def test_range_timestamps_are_reviewed_and_sections_are_rebuilt_once(self):
        draft = "# 회의 정리\n\n## 정한 것\n- [00:01:00~00:02:00] 이견 없는 운영안.\n"
        rows = minutes._timed_rows(draft)
        self.assertEqual(1, len(rows))
        final, report = minutes._apply_review(draft, '[{"line":1,"result":"모름","section":"확인 필요한 것"}]')
        self.assertIn("[00:01:00~00:02:00] 이견 없는 운영안. [확인 필요]", final)
        self.assertEqual(1, final.count("## 확인 필요한 것"))
        self.assertNotIn("## 정한 것", final)
        self.assertIn("확인 필요한 것", report)

    def test_hash_collision_uses_separate_output_folder(self):
        out = self.root / "out"
        a = minutes._minutes_dir(self.source, "회의", out, "a" * 64)
        a.mkdir(parents=True)
        (a / "source.sha256").write_text("a" * 64)
        b = minutes._minutes_dir(self.source, "회의", out, "b" * 64)
        self.assertNotEqual(a, b)
        named = self.root / "회의 부장회의 2026-12-29 1444.webm"
        named.write_bytes(b"audio")
        self.assertEqual("2026-12-29-1444-부장회의", minutes._minutes_dir(named, None, out).name)
        audio_digest = minutes.hashlib.sha256(named.read_bytes()).hexdigest()
        audio_dest = minutes._minutes_dir(named, None, out, audio_digest)
        audio_dest.mkdir(parents=True)
        (audio_dest / "source.sha256").write_text(audio_digest)
        self.assertEqual(audio_dest, minutes._minutes_dir(named, None, out, audio_digest))
        renamed_dest = out / "minutes" / "2026-12-29-제목이-바뀐-회의"
        renamed_dest.mkdir()
        (renamed_dest / "source.sha256").write_text("c" * 64)
        complete_dest = out / "minutes" / "2026-12-29-제목이-바뀐-완성본"
        complete_dest.mkdir()
        (complete_dest / "source.sha256").write_text("c" * 64)
        for filename in ("정리본.md", "결정할 것.md", "점검.md"):
            (complete_dest / filename).write_text("", encoding="utf-8")
        self.assertEqual(complete_dest, minutes._minutes_dir(named, None, out, "c" * 64))

    def test_transcription_end_gap_continues_but_exception_stops(self):
        audio = self.root / "회의.wav"
        audio.write_bytes(b"fake")
        def transcribe(_source, out):
            out.write_text("[00:00:01] 끝 문장\n", encoding="utf-8")
            return {"status":"확인 필요", "reason":"끝 시각이 녹음보다 42초 짧아요."}
        calls = []
        def ai(prompt, engine):
            calls.append(prompt)
            if 'JSON 배열만 반환하세요' in prompt:
                return '[]'
            if '정함·이의 없이 넘어감·할 일 후보' in prompt:
                return '{"minutes":"# 정리","used_ids":[],"dropped_ids":[]}'
            if '미결 후보를 안건별' in prompt:
                return '{"minutes":""}'
            return '[]'
        output = minutes.run(audio, transcribe_fn=transcribe, delegate_fn=ai, data_root=self.root / "out")
        self.assertIn("녹음 끝 42초에는 받아쓴 말이 없음", (output / "정리본.md").read_text(encoding="utf-8"))
        with self.assertRaisesRegex(RuntimeError, "전사 예외"):
            minutes.run(audio, transcribe_fn=lambda *_: (_ for _ in ()).throw(RuntimeError("전사 예외")), data_root=self.root / "other")

    def test_delegate_removes_only_final_status_line(self):
        def runner(*_args, **_kwargs):
            return SimpleNamespace(returncode=0, stdout="결과에 [util-ai-delegate] 같은 문구가 있음\n끝 답\n[util-ai-delegate] codex account=default 2s\n", stderr="")
        answer = minutes._delegate("질문", "codex", repo=self.root, runner=runner)
        self.assertEqual("결과에 [util-ai-delegate] 같은 문구가 있음\n끝 답", answer)

    def test_two_extractions_dedupe_same_quote_but_keep_different_kinds(self):
        a = [{"kind":"미결", "quote":"같은 문장"}]
        b = [{"kind":"미결", "quote":"같은  문장"}, {"kind":"정함", "quote":"같은 문장"}]
        combined = minutes._combine_candidates(a, b)
        self.assertEqual(["미결", "정함"], [x["kind"] for x in combined])

    def test_json_reader_takes_first_complete_value_before_trailing_text(self):
        self.assertEqual({"minutes":"ok"}, minutes._json('답입니다: {"minutes":"ok"}\n추가 설명 {JSON 아님}'))

    def test_delegate_json_retries_wrong_json_shape_once(self):
        calls = []
        def fake(prompt, engine):
            calls.append(prompt)
            return '[]' if len(calls) == 1 else '{"minutes":"ok"}'
        result = minutes._delegate_json("요청", "codex", fake, dict, "시험")
        self.assertEqual({"minutes":"ok"}, result)
        self.assertEqual(2, len(calls))
        self.assertIn("JSON 객체만 반환하세요", calls[1])

    def test_cap_records_every_removed_line(self):
        draft = "## 확인 필요한 것\n" + "".join(f"- [{i:02}:00:00] 확인 {i}\n" for i in range(12))
        removed = []
        capped = minutes._cap_sections(draft, removed)
        self.assertEqual(10, capped.count("- ["))
        self.assertEqual(2, len(removed))

    def test_candidate_reference_supplies_timestamp_and_canonical_heading(self):
        numbered = [{"id":1,"time":"00:12:34","verified":True}]
        fixed = minutes._materialize_candidate_times(
            "## 정함\n- 일정이 정해졌다. [후보:1]\n", numbered)
        fixed = minutes._normalize_draft(fixed)
        self.assertIn("## 정한 것", fixed)
        self.assertIn("[00:12:34] 일정이 정해졌다.", fixed)

    def test_fuzzy_transcript_is_not_inferred_and_unanimous_needs_clear_context(self):
        candidate_prompt = minutes._candidate_prompt("[00:20:10] 말이 끊긴 전사", 1, 1)
        self.assertIn("뜻을 짐작하지 마세요", candidate_prompt)
        transcript = "[00:08:00] 제안입니다.\n[00:08:10] 좋습니다.\n[00:08:20] 다음 안건입니다."
        prompt, numbered = minutes._actionable_merge_prompt(
            [{"kind":"이의 없이 넘어감", "time":"00:08:00", "quote":"제안입니다."}], transcript)
        self.assertEqual("[00:08:00] 제안입니다.\n[00:08:10] 좋습니다.\n[00:08:20] 다음 안건입니다.", numbered[0]["context"])
        self.assertIn("여러 참석자의 찬성과 진행자의 받는 말·다음 진행이 모두 전사에서 또렷하게 확인될 때만", prompt)
        unresolved = minutes._unresolved_prompt(transcript, [{"kind":"미결", "time":"00:08:00", "quote":"제안입니다."}])
        self.assertIn("결론을 짐작해 쓰지 마세요", unresolved)
        self.assertIn('"unclear"', unresolved)

    def test_unclear_likely_decision_gets_confirmation_line_without_guessing(self):
        lines = minutes._unclear_confirmation_lines([
            {"time":"00:20:10", "topic":"도서관 여는 시간", "likely_decision_or_followup":True},
            {"time":"00:31:00", "topic":"다른 흐린 자리", "likely_decision_or_followup":False},
        ])
        self.assertEqual(1, len(lines))
        self.assertIn("[00:20:10] 도서관 여는 시간: 무슨 이야기였고 결론이 잘 안 들림", lines[0])

    def test_incorrectly_fixed_decision_moves_to_confirmation(self):
        draft = "# 회의 정리\n\n## 정한 것\n- [00:00:08] 안건이 결정됐다.\n"
        final, _ = minutes._apply_review(
            draft,
            '[{"line":1,"result":"틀림","fix":"실제로는 결론이 나지 않았다.","section":"정한 것"}]')
        self.assertIn("## 확인 필요한 것", final)
        self.assertIn("실제로는 결론이 나지 않았다. [확인 필요]", final)
        self.assertNotIn("## 정한 것", final)

    def test_missing_candidate_is_reasked_then_written_to_report(self):
        calls = []
        def fake(prompt, engine):
            calls.append(prompt)
            if 'JSON 배열만 반환하세요' in prompt:
                return '[{"kind":"정함","content":"날짜를 정한다","quote":"말한 사람 1: 협의 일정을 다음 주에 정하겠습니다."}]'
            if '정함·이의 없이 넘어감·할 일 후보' in prompt:
                return '{"minutes":"# 회의 정리","used_ids":[],"dropped_ids":[]}'
            if '앞선 결과에서 누락된 번호' in prompt:
                return '{"minutes":"","used_ids":[],"dropped_ids":[]}'
            if '미결 후보를 안건별' in prompt:
                return '{"minutes":""}'
            return '[]'
        out = minutes.run(self.source, delegate_fn=fake, data_root=self.root / 'missing')
        report = (out / '점검.md').read_text(encoding='utf-8')
        self.assertTrue(any('누락된 번호' in p for p in calls))
        self.assertIn('번호가 결과와 제외 이유 어느 쪽에도 없음', report)

    def test_failed_transcription_stops_before_ai(self):
        audio = self.root / "bad.wav"
        audio.write_bytes(b"fake")
        with self.assertRaisesRegex(RuntimeError, "실패 이유"):
            minutes.run(audio, transcribe_fn=lambda *_: {"status":"실패", "reason":"실패 이유"}, data_root=self.root / "out")

    def test_opinion_is_dropped_and_empty_decision_has_no_time(self):
        draft = "# 회의 정리\n\n## 정한 것\n- [00:00:08] 설문 결과를 소개함.\n"
        final, report = minutes._apply_review(
            draft, '[{"line":1,"result":"의견","evidence":"00:00:08","section":"확인 필요한 것"}]')
        self.assertIn("## 정한 것\n- 정한 것 없음", final)
        self.assertNotIn("설문 결과", final)
        self.assertIn("의견으로 판정되어 제외", report)

    def test_lines_from_decisions_come_first_in_confirmation(self):
        draft = "# 회의 정리\n\n## 확인 필요한 것\n- [00:01:00] 우산꽂이 자리\n## 정한 것\n- [00:02:00] 도서관을 연다.\n"
        answer = '[{"line":1,"result":"모름","section":"확인 필요한 것"},{"line":2,"result":"모름","section":"확인 필요한 것"}]'
        final, _ = minutes._apply_review(draft, answer)
        self.assertLess(final.index("도서관을 연다"), final.index("우산꽂이 자리"))

    def test_decision_survives_when_many_tasks_need_confirmation(self):
        draft = ("# 회의 정리\n\n## 할 일\n" + "".join(f"- [00:01:{i:02}] 우산 {i}번을 옮긴다.\n" for i in range(12))
                 + "## 이의 없이 넘어감\n- [00:02:00] 도서관을 연다.\n")
        answer = json.dumps([{"line": i, "result": "모름", "section": "확인 필요한 것"} for i in range(1, 14)])
        final, _ = minutes._apply_review(draft, answer)
        kept = minutes._cap_sections(final)
        self.assertIn("도서관을 연다", kept)
        self.assertLess(kept.index("우산 0번"), kept.index("우산 1번"))

    def test_fixed_line_uses_only_nearby_transcript_evidence_time(self):
        draft = "# 회의 정리\n\n## 정한 것\n- [00:00:08] 잘못 적힌 줄.\n"
        transcript = "[00:00:08] 앞 문장.\n[00:00:19] 실제 고친 내용은 이 문장입니다.\n[00:05:00] 무관한 문장.\n"
        answer = '[{"line":1,"result":"틀림","fix":"실제 고친 내용은 이 문장입니다.","evidence":"00:00:19","section":"정한 것"}]'
        final, _ = minutes._apply_review(draft, answer, transcript=transcript)
        self.assertIn("[00:00:19] 실제 고친 내용", final)
        final, _ = minutes._apply_review(draft, answer.replace("00:00:19", "00:05:00"), transcript=transcript)
        self.assertIn("[00:00:08] 실제 고친 내용", final)  # 무관한 근거 시각 대신 원래 시각을 지킨다

    def test_discussion_over_eight_is_combined_not_dropped(self):
        draft = "# 회의 정리\n\n## 더 논의할 것\n" + "\n".join(f"- [00:00:{i:02}] 안건 {i}." for i in range(9))
        def combine(prompt, engine):
            self.assertIn("안건 8", prompt)
            return '{"minutes":"- [00:00:00] 안건 0~4를 함께 검토. [번호:1,2,3,4,5]\\n- [00:00:05] 안건 5~8을 함께 검토. [번호:6,7,8,9]"}'
        result = minutes._compress_discussion(draft, combine, "test")
        self.assertEqual(2, len([line for line in result.splitlines() if line.startswith("- ")]))
        self.assertIn("안건 5~8", result)


    def test_automatic_folder_uses_short_title_from_minutes(self):
        folder = self.root / "out" / "minutes" / "2026-12-30-meeting"
        folder.mkdir(parents=True)
        (folder / "source.sha256").write_text("a" * 64, encoding="utf-8")
        prompts = []
        def title(prompt, _engine):
            prompts.append(prompt)
            return "Agenda review"
        result = minutes._title_folder(folder, "# Meeting\n", title, "test", "a" * 64)
        self.assertEqual("2026-12-30-Agenda-review", result.name)
        self.assertEqual(1, len(prompts))
        self.assertIn("Meeting", prompts[0])

    def test_shared_result_is_published_then_reused_by_other_pc(self):
        shared = self.root / "drive" / "회의판"
        shared.mkdir(parents=True)
        (shared / "minutes").mkdir()
        (shared / "README.txt").write_text("shared", encoding="utf-8")
        old_env = os.environ.get("ADMIN_MEETING_BOARD__SHARED_DIR")
        os.environ["ADMIN_MEETING_BOARD__SHARED_DIR"] = str(shared)
        self.assertEqual(shared, minutes._shared_minutes_root())
        if old_env is None:
            os.environ.pop("ADMIN_MEETING_BOARD__SHARED_DIR", None)
        else:
            os.environ["ADMIN_MEETING_BOARD__SHARED_DIR"] = old_env
        original_root = minutes._shared_minutes_root
        original_data_dir = minutes.skill_env.data_dir
        minutes._shared_minutes_root = lambda: shared
        minutes.skill_env.data_dir = lambda skill, *sub, **kwargs: self.root / "pc-local" / skill
        try:
            calls = []
            def fake(prompt, engine):
                calls.append(prompt)
                if 'JSON 배열만 반환하세요' in prompt:
                    return '[]'
                if '정함·이의 없이 넘어감·할 일 후보' in prompt:
                    return '{"minutes":"# 정리","used_ids":[],"dropped_ids":[]}'
                if '미결 후보를 안건별' in prompt:
                    return '{"minutes":""}'
                return '[]'
            out = minutes.run(self.source, delegate_fn=fake)
            self.assertEqual(shared / "minutes", out.parent)
            self.assertTrue((out / "정리본.md").is_file())
            count = len(calls)
            self.assertEqual(out, minutes.run(self.source, delegate_fn=lambda *_: self.fail("shared result should be reused")))
            self.assertEqual(count, len(calls))
        finally:
            minutes._shared_minutes_root = original_root
            minutes.skill_env.data_dir = original_data_dir

    def test_same_audio_hash_reuses_shared_transcript_without_transcriber(self):
        shared = self.root / "drive"
        shared.mkdir()
        (shared / "README.txt").write_text("shared", encoding="utf-8")
        audio = self.root / "same.wav"
        audio.write_bytes(b"same recording bytes")
        digest = minutes._digest_file(audio)
        completed = shared / "minutes" / "already-done"
        completed.mkdir(parents=True)
        (completed / "source.sha256").write_text(digest + "\n", encoding="utf-8")
        (completed / "전사.txt").write_text("cached transcript", encoding="utf-8")
        (completed / "정리본.md").write_text("# cached", encoding="utf-8")
        (completed / "점검.md").write_text("# checked", encoding="utf-8")
        original_root = minutes._shared_minutes_root
        minutes._shared_minutes_root = lambda: shared
        try:
            result = minutes.run(audio, transcribe_fn=lambda *_: self.fail("same hash must skip transcription"))
            self.assertEqual(completed, result)
        finally:
            minutes._shared_minutes_root = original_root

    def test_transcript_published_before_failure_can_resume_on_another_pc(self):
        shared = self.root / "drive"
        (shared / "minutes" / "2026-12-30-case").mkdir(parents=True)
        (shared / "README.txt").write_text("shared", encoding="utf-8")
        partial = shared / "minutes" / "2026-12-30-case"
        source = self.root / "2026-12-30-case" / "same.wav"
        source.parent.mkdir()
        source.write_bytes(b"audio")
        digest = minutes._digest_file(source)
        (partial / "source.sha256").write_text(digest + "\n", encoding="utf-8")
        (partial / "\uc804\uc0ac.txt").write_text("[00:01:00] transcript line", encoding="utf-8")
        original_root = minutes._shared_minutes_root
        original_data_dir = minutes.skill_env.data_dir
        minutes._shared_minutes_root = lambda: shared
        minutes.skill_env.data_dir = lambda skill, *sub, **kwargs: self.root / "other-pc" / skill
        try:
            calls = []
            def resume(prompt, engine):
                calls.append(prompt)
                if engine == "agy":
                    return "[]"
                if "정함·이의 없이 넘어감·할 일 후보" in prompt:
                    return '{"minutes":"# 정리\\n\\n## 정한 것\\n- 정한 것 없음","dropped_ids":[]}'
                if "미결 후보를 안건별" in prompt:
                    return '{"minutes":""}'
                return "[]"
            result = minutes.run(partial / "\uc804\uc0ac.txt", name="case", delegate_fn=resume,
                                 transcribe_fn=lambda *_: self.fail("must resume from transcript"))
            self.assertTrue(calls)
            self.assertTrue((result / "정리본.md").is_file())
            self.assertEqual(digest, (result / "source.sha256").read_text(encoding="utf-8").strip())
        finally:
            minutes._shared_minutes_root = original_root
            minutes.skill_env.data_dir = original_data_dir

    def test_missing_or_lost_shared_folder_keeps_partial_work_local(self):
        original_root = minutes._shared_minutes_root
        original_data_dir = minutes.skill_env.data_dir
        missing = self.root / "not-mounted"
        minutes._shared_minutes_root = lambda: missing if missing.exists() else None
        minutes.skill_env.data_dir = lambda skill, *sub, **kwargs: self.root / "pc-local" / skill
        try:
            self.assertIsNone(minutes._shared_minutes_root())
            shared = self.root / "drive"
            shared.mkdir()
            (shared / "README.txt").write_text("shared", encoding="utf-8")
            minutes._shared_minutes_root = lambda: shared if shared.exists() else None
            def interrupted(prompt, engine):
                shared.rename(missing)
                raise RuntimeError("interrupted")
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                minutes.run(self.source, delegate_fn=interrupted)
            self.assertTrue((self.root / "pc-local" / "admin-meeting-board" / "minutes").is_dir())
            self.assertFalse(missing.exists() and list(missing.glob("20*-*")))
        finally:
            minutes._shared_minutes_root = original_root
            minutes.skill_env.data_dir = original_data_dir


    def test_three_timestamp_shapes_normalize_to_same_chunks_without_text_loss(self):
        forms = [
            "[00:15] 참석자 1: alpha\n[16:15] 참석자 2: beta\n",
            "[1:02:03] 참석자 1: alpha\n[1:18:03] 참석자 2: beta\n",
            "[00:00:15] 말한 사람 1: alpha\n[00:16:15] 말한 사람 2: beta\n",
        ]
        normalized = [minutes._canonical_transcript(value) for value in forms]
        self.assertEqual(normalized[0], normalized[2])
        self.assertEqual(2, len(minutes._chunks(normalized[0])))
        self.assertEqual(2, len(minutes._chunks(normalized[1])))
        self.assertEqual([2, 2, 2], [len(x.splitlines()) for x in normalized])
        self.assertIn("alpha", normalized[0])
        self.assertIn("beta", normalized[0])

    def test_long_transcript_without_usable_timestamps_stops(self):
        with self.assertRaisesRegex(ValueError, "시각을 하나도 찾지 못했어요"):
            minutes._chunks("말 " * 3000)
        with self.assertRaisesRegex(ValueError, "구간 시각을 제대로 찾지 못했어요"):
            minutes._chunks("[00:00:00] " + "말 " * 3500 + "\n[00:01:00] 끝")










    def test_agenda_card_groups_candidates_and_keeps_later_resolution(self):
        folder=self.root/"cards"; (folder/"구간").mkdir(parents=True)
        (folder/"전사.txt").write_text("[00:00:10] 말한 사람 1: 개학 첫날은 4교시로 하자는 의견입니다.\n[00:00:20] 말한 사람 1: 개학 첫날은 4교시로 하겠습니다.\n",encoding="utf-8")
        (folder/"구간"/"001.json").write_text(json.dumps([{"kind":"미결","content":"개학 첫날","time":"00:00:10","quote":"개학 첫날은 4교시로 하자는 의견입니다."},{"kind":"정함","content":"개학 첫날","time":"00:00:20","quote":"개학 첫날은 4교시로 하겠습니다."}],ensure_ascii=False),encoding="utf-8")
        calls=[]
        def delegate(prompt,_engine):
            calls.append(prompt)
            if "후보를 같은 안건끼리" in prompt: return json.dumps({"groups":[{"topic":"개학 첫날 시수","ids":[1,2]}],"not_topics":[]},ensure_ascii=False)
            if "안건 이름만 비교" in prompt: return '{"groups":[[0]]}'
            return json.dumps({"cards":[{"ids":[1,2],"topic":"개학 첫날 시수","status":"decided","content":"개학 첫날은 4교시로 한다.","evidence":[{"quote":"개학 첫날은 4교시로 하겠습니다.","speaker":"말한 사람 1"}]}]},ensure_ascii=False)
        minutes.ensure_decisions(folder,delegate); text=(folder/"결정할 것.md").read_text(encoding="utf-8")
        self.assertIn("개학 첫날은 4교시로 한다.",text); self.assertEqual(1,text.count("개학 첫날 시수")); self.assertEqual(3,len(calls))
        self.assertIn("말한 사람 1: 개학 첫날은 4교시로 하자는 의견입니다.", calls[1])
        self.assertIn("## 먼저 확인하면 결정이 쉬워지는 것", text)
        self.assertTrue((folder/"카드응답"/"카드-001.json").is_file())
        self.assertIn("서로 다른 세부 쟁점",calls[-1])

    def test_context_uses_quote_or_candidate_time_and_combines_agenda_ranges(self):
        transcript=("[00:00:10] 말한 사람 1: 제안합니다.\n"
                    "이어지는 발언입니다.\n"
                    "[00:01:30] 말한 사람 2: 동의합니다.\n"
                    "[00:05:00] 말한 사람 3: 다른 이야기입니다.\n")
        self.assertIn("말한 사람 1: 제안합니다. 이어지는 발언입니다.", minutes._context(transcript,"제안합니다."))
        combined=minutes._contexts_for_candidates(transcript,[{"time":"00:00:10"},{"quote":"동의합니다."}])
        self.assertIn("동의합니다.",combined)
        self.assertNotIn("다른 이야기입니다.",combined)
        self.assertEqual("[전사 문맥을 찾지 못함]",minutes._contexts_for_candidates("",[{"quote":"찾을 수 없음"}]))

    def test_card_time_ranges_sort_by_start_time(self):
        self.assertEqual(60,minutes._time_key("00:01:00–00:02:00"))

    def test_card_candidate_files_read_only_combined_json(self):
        folder=self.root/"combined-candidates"; (folder/"구간").mkdir(parents=True)
        (folder/"전사.txt").write_text("[00:00:10] 말한 사람 1: 실제 후보입니다.\n",encoding="utf-8")
        for name,quote in (("001.json","실제 후보입니다."),("001-1.json","중복 원본 하나."),("001-2.json","중복 원본 둘.")):
            (folder/"구간"/name).write_text(json.dumps([{"kind":"미결","content":quote,"time":"00:00:10","quote":quote}],ensure_ascii=False),encoding="utf-8")
        def delegate(prompt,_engine):
            if "후보를 같은 안건끼리" in prompt: return '{"groups":[{"topic":"실제 후보","ids":[1]}],"not_topics":[]}'
            if "안건 이름만 비교" in prompt: return '{"groups":[[0]]}'
            return '{"cards":[{"ids":[1],"topic":"실제 후보","status":"discussion","content":"논의"}]}'
        minutes.ensure_decisions(folder,delegate)
        self.assertIn("전체 후보 1개",(folder/"점검.md").read_text(encoding="utf-8"))
        self.assertNotIn("중복 원본",(folder/"결정할 것.md").read_text(encoding="utf-8"))

    def test_card_rejects_unverified_quotes_and_requires_two_distinct_speakers(self):
        transcript=("[00:00:10] 말한 사람 1: 혼자 말한 찬성입니다.\n"
                    "[00:00:20] 말한 사람 2: 다른 사람의 반대입니다.\n")
        self.assertIsNone(minutes._quote_time(transcript,"전사에 없는 인용입니다."))
        self.assertEqual("00:00:20",minutes._quote_time(transcript,"다른 사람의 반대입니다."))
        # 카드 지시에는 합의에 필요한 서로 다른 두 사람과 실제 전사 대조가 명시돼 있다.
        folder=self.root/"speaker-check"; (folder/"구간").mkdir(parents=True)
        (folder/"전사.txt").write_text(transcript,encoding="utf-8")
        (folder/"구간"/"001.json").write_text(json.dumps([{"kind":"모인 것","content":"찬성","time":"00:00:10","quote":"혼자 말한 찬성입니다."}],ensure_ascii=False),encoding="utf-8")
        prompts=[]
        def delegate(prompt,_engine):
            prompts.append(prompt)
            if "후보를 같은 안건끼리" in prompt:return '{"groups":[{"topic":"찬성","ids":[1]}],"not_topics":[]}'
            if "안건 이름만 비교" in prompt:return '{"groups":[[0]]}'
            return '{"cards":[{"ids":[1],"topic":"찬성","status":"discussion","content":"이야기만 나옴","evidence":[{"quote":"거짓 인용","speaker":"말한 사람 2"}]}]}'
        minutes.ensure_decisions(folder,delegate)
        self.assertIn("말한 사람",prompts[1]); self.assertIn("모인 것",prompts[1])
        self.assertNotIn("거짓 인용",(folder/"결정할 것.md").read_text(encoding="utf-8"))
        evidence=[{"quote":"혼자 말한 찬성입니다.","speaker":"말한 사람 1"},
                  {"quote":"다른 사람의 반대입니다.","speaker":"말한 사람 2"}]
        self.assertEqual(2,len(minutes._verified_evidence(transcript,evidence)))
        self.assertEqual(1,len(minutes._verified_evidence(transcript,evidence[:1])))
        self.assertIn("진행자가 받는 말",prompts[1])

    def test_aligned_card_requires_a_verified_facilitator_acknowledgment(self):
        transcript="[00:00:10] 말한 사람 1: 그렇게 합시다.\n[00:00:20] 말한 사람 2: 저도 동의합니다.\n"
        self.assertIsNone(minutes._quote_time(transcript,"진행자가 정리했습니다."))
        self.assertEqual("00:00:20",minutes._quote_time(transcript,"저도 동의합니다."))

    def test_silent_card_requires_multiple_verified_transition_quotes(self):
        transcript=("[00:00:10] 말한 사람 1: 이번에는 운동회를 없앱시다.\n"
                    "[00:00:20] 말한 사람 1: 의견 있으세요?\n"
                    "[00:00:30] 말한 사람 2: 다음 안건으로 가겠습니다.\n")
        evidence=minutes._verified_evidence(transcript,[
            {"quote":"이번에는 운동회를 없앱시다.","speaker":"말한 사람 1"},
            {"quote":"다음 안건으로 가겠습니다.","speaker":"말한 사람 2"},
            {"quote":"다른 안건으로 넘어갑니다.","speaker":"말한 사람 2"},
        ])
        self.assertEqual(2,len(evidence))
        by_id={1:{"proposal_quote":"이번에는 운동회를 없앱시다.","question_quote":"의견 있으세요?","transition_quote":"다음 안건으로 가겠습니다."}}
        self.assertFalse(minutes._silent_quotes_match({"ids":[1],"evidence":evidence},by_id))
        complete=minutes._verified_evidence(transcript,[
            {"quote":"이번에는 운동회를 없앱시다.","speaker":"말한 사람 1"},
            {"quote":"의견 있으세요?","speaker":"말한 사람 1"},
            {"quote":"다음 안건으로 가겠습니다.","speaker":"말한 사람 2"},
        ])
        self.assertTrue(minutes._silent_quotes_match({"ids":[1],"evidence":complete},by_id))

    def test_summary_decided_and_aligned_sections_follow_cards(self):
        folder=self.root/"sync-sections"; folder.mkdir()
        (folder/"정리본.md").write_text("# 정리\n\n## 정한 것\n- 옛 결정\n\n## 모인 것\n- 옛 합의\n\n## 할 일\n- 남겨 둠\n",encoding="utf-8")
        minutes._sync_minutes_decision_sections(folder,[
            {"status":"decided","topic":"날짜","content":"12일로 정함","time":"00:01:00"},
            {"status":"aligned","topic":"장소","content":"강당을 쓴다","time":"00:02:00"},
        ])
        text=(folder/"정리본.md").read_text(encoding="utf-8")
        self.assertIn("날짜: 12일로 정함",text); self.assertIn("장소: 강당을 쓴다",text)
        self.assertNotIn("옛 결정",text); self.assertNotIn("옛 합의",text); self.assertIn("남겨 둠",text)

    def test_decision_heading_uses_meeting_day_metadata(self):
        folder=self.root/"2026-12-31-PR350-4차-셋이서"; (folder/"구간").mkdir(parents=True)
        (folder/"전사.txt").write_text("[00:00:01] 말한 사람 1: 안건입니다.\n",encoding="utf-8")
        (folder/"회의일.txt").write_text("2026-12-30\n",encoding="utf-8")
        (folder/"구간"/"001.json").write_text(json.dumps([{"kind":"미결","content":"안건","time":"00:00:01","quote":"안건입니다."}],ensure_ascii=False),encoding="utf-8")
        def delegate(prompt,_engine):
            if "후보를 같은 안건끼리" in prompt:return '{"groups":[{"topic":"안건","ids":[1]}],"not_topics":[]}'
            if "안건 이름만 비교" in prompt:return '{"groups":[[0]]}'
            return '{"cards":[{"ids":[1],"topic":"안건","status":"discussion","content":"안건 논의"}]}'
        minutes.ensure_decisions(folder,delegate)
        self.assertTrue((folder/"결정할 것.md").read_text(encoding="utf-8").startswith("# 결정할 것 (2026-12-30 PR350-4차-셋이서)"))

    def test_first_checks_only_lists_unresolved_confirmation_questions(self):
        cards=[{"status":"decided","check_message":"이미 확인된 일입니다."},
               {"status":"discussion","open":"날짜","check_message":"날짜가 확정됐나요?"},
               {"status":"discussion","open":"담당","check_message":"담당은 정해지지 않았습니다."}]
        self.assertEqual([cards[1]],minutes._first_checks(cards))

    def test_missing_group_number_is_reasked(self):
        folder=self.root/"missing-card"; (folder/"구간").mkdir(parents=True)
        (folder/"전사.txt").write_text("[00:00:10] 말한 사람 1: 날짜를 정합니다.\n",encoding="utf-8")
        (folder/"구간"/"001.json").write_text(json.dumps([{"kind":"미결","content":"날짜","time":"00:00:10","quote":"날짜를 정합니다."}]),encoding="utf-8")
        calls=[]
        def delegate(prompt,_engine):
            calls.append(prompt)
            if len(calls)==1: return '{"groups":[],"not_topics":[]}'
            if len(calls)==2: return '{"groups":[{"topic":"날짜","ids":[1]}],"not_topics":[]}'
            if "안건 이름만 비교" in prompt: return '{"groups":[[0]]}'
            return '{"cards":[{"ids":[1],"topic":"날짜","status":"discussion","content":"날짜 논의"}]}'
        minutes.ensure_decisions(folder,delegate)
        self.assertEqual(4,len(calls)); self.assertIn("날짜",(folder/"결정할 것.md").read_text(encoding="utf-8"))

    def test_not_topic_does_not_count_as_failed_card(self):
        folder=self.root/"excluded-card"; (folder/"구간").mkdir(parents=True)
        (folder/"전사.txt").write_text("[00:00:10] 말한 사람 1: 인사드립니다.\n",encoding="utf-8")
        (folder/"구간"/"001.json").write_text(json.dumps([{"kind":"미결","content":"소개","time":"00:00:10","quote":"인사드립니다."}],ensure_ascii=False),encoding="utf-8")
        def delegate(prompt,_engine):
            if "후보를 같은 안건끼리" in prompt:return '{"groups":[],"not_topics":[{"id":1,"reason":"진행 인사"}]}'
            return '{"groups":[]}'
        minutes.ensure_decisions(folder,delegate)
        audit=(folder/"점검.md").read_text(encoding="utf-8")
        self.assertIn("번호 분류 1/1개, 카드 판정 0/0개",audit)
        self.assertNotIn("카드 판정 실패",audit)

    def test_action_candidates_are_rendered_with_owner_due_and_verified_quote(self):
        transcript="[00:15:29] 말한 사람 1: 제가 작업해서 부장님들께 보여드리겠습니다.\n"
        candidates={1:{"kind":"할 일","content":"일정안을 작업해 부장 회의에서 보여주기","who":"말한 사람 1","when":"부장 회의 때","quote":"제가 작업해서 부장님들께 보여드리겠습니다."},
                    2:{"kind":"할 일","content":"없는 인용은 제외","who":"말한 사람 2","when":"내년","quote":"전사에 없는 요청입니다."}}
        cards=[{"ids":[1],"topic":"학사 일정","content":"일정안 논의","status":"discussion"}]
        rows,audit=minutes._task_rows(cards,candidates,transcript)
        self.assertEqual(1,len(rows)); self.assertEqual("말한 사람 1",rows[0]["who"])
        self.assertEqual("부장 회의 때",rows[0]["when"]); self.assertIn("후보 2번",audit[0])

if __name__ == "__main__":
    unittest.main()
