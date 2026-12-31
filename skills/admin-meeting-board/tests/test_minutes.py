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
        self.assertEqual(8, len(calls))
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

    def test_aligned_needs_real_quotes_from_two_distinct_speakers(self):
        folder = self.root / "2026-12-30-시험"
        folder.mkdir()
        (folder / "전사.txt").write_text(
            "[00:00:10] 말한 사람 1: 그 안으로 하자는 데 동의합니다.\n"
            "[00:00:15] 말한 사람 1: 그 안이라면 진행해도 좋습니다.\n"
            "[00:00:20] 말한 사람 2: 그 안으로 하자는 데 동의합니다.\n", encoding="utf-8")
        (folder / "정리본.md").write_text("## 더 논의할 것\n- 이 안을 정할지 확인한다.\n", encoding="utf-8")
        answer = {"aligned": [{"topic":"이 안", "shared":"동의", "open":"기간", "opposition":False,
            "evidence":[{"speaker":"말한 사람 1", "quote":"그 안으로 하자는 데 동의합니다."},
                        {"speaker":"말한 사람 1", "quote":"그 안이라면 진행해도 좋습니다."}], "ids":[1], "time":"00:00:10"}]}
        minutes.ensure_decisions(folder, lambda *_: json.dumps(answer, ensure_ascii=False))
        result = (folder / "결정할 것.md").read_text(encoding="utf-8")
        self.assertNotIn("| 이 안 |", result)
        self.assertIn("## 이야기만 나오고 안이 없는 것", result)

    def test_aligned_accepts_quotes_only_when_two_speakers_match_transcript(self):
        folder = self.root / "2026-12-30-시험"
        folder.mkdir()
        (folder / "전사.txt").write_text(
            "[00:00:10] 말한 사람 1: 그 안으로 하자는 데 동의합니다.\n"
            "[00:00:20] 말한 사람 2: 그 안으로 하자는 데 동의합니다.\n", encoding="utf-8")
        (folder / "정리본.md").write_text("## 더 논의할 것\n- 이 안을 정할지 확인한다.\n", encoding="utf-8")
        answer = {"aligned": [{"topic":"이 안", "shared":"동의", "open":"기간", "opposition":False,
            "evidence":[{"speaker":"말한 사람 1", "quote":"그 안으로 하자는 데 동의합니다."},
                        {"speaker":"말한 사람 2", "quote":"그 안으로 하자는 데 동의합니다."}], "ids":[1], "time":"00:00:10"}]}
        minutes.ensure_decisions(folder, lambda *_: json.dumps(answer, ensure_ascii=False))
        result = (folder / "결정할 것.md").read_text(encoding="utf-8")
        self.assertIn("| 이 안 | 동의 | 기간 | 00:00:10 |", result)
        self.assertIn("# 결정할 것 (2026-12-30 시험)", result)
        self.assertNotIn("## 점검", result)

    def test_decision_heading_uses_meeting_fallback_when_folder_title_is_blank(self):
        folder = self.root / "2026-12-30-"
        folder.mkdir()
        (folder / "전사.txt").write_text("[00:00:10] 말한 사람 1: 인사합니다.\n", encoding="utf-8")
        (folder / "정리본.md").write_text("# 회의 정리\n", encoding="utf-8")
        minutes.ensure_decisions(folder, lambda *_: "{}")
        heading = (folder / "결정할 것.md").read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual("# 결정할 것 (2026-12-30 회의)", heading)

    def test_divided_rejects_same_speaker_and_keeps_only_verified_conflicting_options(self):
        folder = self.root / "2026-12-30-시험"
        folder.mkdir()
        (folder / "전사.txt").write_text(
            "[00:00:10] 말한 사람 1: 첫째 안으로 하자는 말입니다.\n"
            "[00:00:20] 말한 사람 2: 둘째 안으로 하자는 말입니다.\n", encoding="utf-8")
        (folder / "정리본.md").write_text("## 더 논의할 것\n- 두 안을 고른다.\n", encoding="utf-8")
        answer = {"divided": [{"topic":"운영안", "conflict":True, "ids":[1], "options":[
            {"text":"첫째 안", "speaker":"말한 사람 1", "quote":"첫째 안으로 하자는 말입니다."},
            {"text":"둘째 안", "speaker":"말한 사람 1", "quote":"둘째 안으로 하자는 말입니다."},
        ]}]}
        minutes.ensure_decisions(folder, lambda *_: json.dumps(answer, ensure_ascii=False))
        result = (folder / "결정할 것.md").read_text(encoding="utf-8")
        self.assertNotIn("## 의견이 갈린 것\n운영안", result)
        self.assertIn("## 이야기만 나오고 안이 없는 것", result)

    def test_one_minutes_line_can_split_aligned_topic_from_other_discussion(self):
        folder = self.root / "2026-12-30-시험"
        folder.mkdir()
        (folder / "전사.txt").write_text(
            "[00:00:10] 말한 사람 1: 안내문을 보내는 데 동의합니다.\n"
            "[00:00:20] 말한 사람 2: 안내문을 보내는 데 동의합니다.\n", encoding="utf-8")
        (folder / "정리본.md").write_text("## 더 논의할 것\n- 안내문 발송과 담당 일정 논의.\n", encoding="utf-8")
        answer = {
            "aligned": [{"topic":"안내문 발송", "shared":"보내기로 함", "open":"날짜",
                         "opposition":False, "ids":[1], "evidence":[
                             {"speaker":"말한 사람 1", "quote":"안내문을 보내는 데 동의합니다."},
                             {"speaker":"말한 사람 2", "quote":"안내문을 보내는 데 동의합니다."}]}],
            "discussion": [{"text":"담당 일정", "ids":[1]}],
        }
        minutes.ensure_decisions(folder, lambda *_: json.dumps(answer, ensure_ascii=False))
        result = (folder / "결정할 것.md").read_text(encoding="utf-8")
        self.assertIn("| 안내문 발송 | 보내기로 함 | 날짜 | 00:00:10 |", result)
        self.assertIn("- 담당 일정", result)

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

    def test_minute_second_timestamps_are_in_range_and_empty_decision_is_not_counted(self):
        self.assertEqual(3360, minutes._seconds("56:00"))
        folder = self.root / "timestamp-case"
        folder.mkdir()
        (folder / "전사.txt").write_text("[00:00] start\n[56:00] end\n", encoding="utf-8")
        (folder / "정리본.md").write_text(
            "## 정한 것\n- 정한 것 없음\n", encoding="utf-8")
        called = []
        minutes.ensure_decisions(folder, lambda *_: called.append(1))
        self.assertEqual([], called)
        result = (folder / "결정할 것.md").read_text(encoding="utf-8")
        self.assertIn("- 없음", result)
        self.assertNotIn("시각 확인 필요", result)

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

    def test_decision_support_requires_real_quote_and_distinct_speakers(self):
        folder = self.root / "evidence"
        folder.mkdir()
        (folder / "전사.txt").write_text(
            "[00:00:10] 말한 사람 1: 일정은 금요일로 하자는 안입니다.\n"
            "[00:00:20] 말한 사람 2: 일정은 금요일로 하자는 안에 동의합니다.\n"
            "[00:00:30] 말한 사람 1: 금요일 일정은 괜찮습니다.\n",
            encoding="utf-8")
        (folder / "정리본.md").write_text("## 더 논의할 것\n- [00:00:10] 일정\n", encoding="utf-8")
        answer = {"aligned": [
            {"topic":"일정", "shared":"금요일", "open":"", "ids":[1], "evidence":[
                {"speaker":"말한 사람 1", "quote":"일정은 금요일로 하자는 안입니다."},
                {"speaker":"말한 사람 1", "quote":"일정은 금요일로 하자는 안입니다."},
                {"speaker":"말한 사람 1", "quote":"금요일 일정은 괜찮습니다."},
                {"speaker":"말한 사람 2", "quote":"지어낸 인용"}]}
        ]}
        minutes.ensure_decisions(folder, lambda *_: json.dumps(answer, ensure_ascii=False))
        result = (folder / "결정할 것.md").read_text(encoding="utf-8")
        self.assertNotIn("| 일정 |", result)
        self.assertIn("## 이야기만 나오고 안이 없는 것", result)

    def test_same_speaker_and_nonconflicting_options_do_not_count_as_division(self):
        self.assertFalse(minutes._options_explicitly_conflict([
            {"text":"금요일로 한다"}, {"text":"금요일에 한다"}]))
        self.assertTrue(minutes._options_explicitly_conflict([
            {"text":"금요일로 한다"}, {"text":"금요일로 하지 않는다"}]))
        folder = self.root / "conflict"
        folder.mkdir()
        (folder / "전사.txt").write_text(
            "[00:00:10] 말한 사람 1: 일정을 금요일로 하자는 의견입니다.\n"
            "[00:00:20] 말한 사람 2: 금요일이 좋겠습니다.\n",
            encoding="utf-8")
        (folder / "정리본.md").write_text("## 더 논의할 것\n- [00:00:10] 일정 선택\n", encoding="utf-8")
        answer = {"divided": [{"topic":"일정", "conflict":True, "ids":[1], "options":[
            {"text":"금요일로 한다", "speaker":"말한 사람 1", "quote":"일정을 금요일로 하자는 의견입니다."},
            {"text":"금요일에 한다", "speaker":"말한 사람 2", "quote":"금요일이 좋겠습니다."}
        ]}]}
        minutes.ensure_decisions(folder, lambda *_: json.dumps(answer, ensure_ascii=False))
        result = (folder / "결정할 것.md").read_text(encoding="utf-8")
        self.assertNotIn("## 의견이 갈린 것\n- 일정", result)

    def test_one_minutes_row_can_be_split_across_decision_sections(self):
        folder = self.root / "split-row"
        folder.mkdir()
        (folder / "전사.txt").write_text(
            "[00:00:10] 말한 사람 1: 도서관 운영 시간을 넓히자는 안입니다.\n"
            "[00:00:20] 말한 사람 2: 운영 시간을 넓히는 데 동의합니다.\n",
            encoding="utf-8")
        (folder / "정리본.md").write_text("## 더 논의할 것\n- [00:00:10] 도서관과 행사 일정\n", encoding="utf-8")
        answer = {"aligned": [{"topic":"도서관 운영 시간", "shared":"시간을 넓힘", "open":"", "opposition":False, "ids":[1], "evidence":[
            {"speaker":"말한 사람 1", "quote":"도서관 운영 시간을 넓히자는 안입니다."},
            {"speaker":"말한 사람 2", "quote":"운영 시간을 넓히는 데 동의합니다."}]}],
            "discussion": [{"text":"행사 일정", "ids":[1]}]}
        minutes.ensure_decisions(folder, lambda *_: json.dumps(answer, ensure_ascii=False))
        result = (folder / "결정할 것.md").read_text(encoding="utf-8")
        self.assertIn("| 도서관 운영 시간 |", result)
        self.assertIn("행사 일정", result)
        self.assertIn("정리본 번호 분류 1/1", (folder / "점검.md").read_text(encoding="utf-8"))

    def test_silent_candidate_is_separate_and_quote_checked(self):
        folder = self.root / "2026-12-30-말없이"
        folder.mkdir()
        (folder / "정리본.md").write_text("## 말없이 넘어간 것 (사람마다 다르게 알 수 있음)\n- [00:00:10] 도서관 여는 시각 8시 40분\n", encoding="utf-8")
        (folder / "전사.txt").write_text(
            "[00:00:10] 말한 사람 1: 도서관은 8시 40분에 열면 어떨까요?\n"
            "[00:00:20] 말한 사람 1: 다른 의견 있으세요?\n"
            "[00:00:30] 말한 사람 1: 다음은 운동회 일정입니다.\n", encoding="utf-8")
        answer = {"silent": [{"topic":"도서관 여는 시각 8시 40분", "proposal_quote":"말한 사람 1: 도서관은 8시 40분에 열면 어떨까요?",
                             "question_quote":"다른 의견 있으세요?", "transition_quote":"다음은 운동회 일정입니다.",
                             "established_basis":"제안했고 다른 의견을 물었습니다.",
                             "not_established_basis":"확정하거나 찬성한다는 말은 확인되지 않았습니다.",
                             "check_message":"도서관은 8시 40분에 여는 것으로 정해진 것으로 알고 진행해도 될까요?", "ids":[1]}]}
        minutes.ensure_decisions(folder, lambda *_: json.dumps(answer, ensure_ascii=False))
        result = (folder / "결정할 것.md").read_text(encoding="utf-8")
        self.assertIn("## 말없이 넘어간 것 (사람마다 다르게 알 수 있음)", result)
        self.assertIn("### 도서관 여는 시각 8시 40분 (00:00:10)", result)
        self.assertIn("- 확인할 말: \"도서관은 8시 40분에 여는 것으로 정해진 것으로 알고 진행해도 될까요?\"", result)

    def test_bad_silent_quote_is_not_rendered(self):
        folder = self.root / "bad-silent"
        folder.mkdir()
        (folder / "정리본.md").write_text("## 말없이 넘어간 것 (사람마다 다르게 알 수 있음)\n- 일정 제안\n", encoding="utf-8")
        (folder / "전사.txt").write_text("[00:00:10] 말한 사람 1: 일정 제안입니다.\n", encoding="utf-8")
        answer = {"silent": [{"topic":"일정", "proposal_quote":"일정 제안입니다.", "transition_quote":"없는 전환 문장",
                             "check_message":"일정으로 진행해도 될까요?", "ids":[1]}]}
        minutes.ensure_decisions(folder, lambda *_: json.dumps(answer, ensure_ascii=False))
        result = (folder / "결정할 것.md").read_text(encoding="utf-8")
        self.assertIn("## 말없이 넘어간 것 (사람마다 다르게 알 수 있음)\n- 없음", result)

    def test_silent_source_row_gets_targeted_retry_when_general_split_omits_it(self):
        folder = self.root / "silent-retry"
        folder.mkdir()
        (folder / "정리본.md").write_text(
            "## 말없이 넘어간 것 (사람마다 다르게 알 수 있음)\n- [00:00:10] 일정 제안\n", encoding="utf-8")
        (folder / "전사.txt").write_text(
            "[00:00:10] 말한 사람 1: 일정을 금요일로 제안합니다.\n"
            "[00:00:20] 말한 사람 1: 다른 의견 있으세요?\n"
            "[00:00:30] 말한 사람 1: 다음은 예산입니다.\n", encoding="utf-8")
        calls = []
        def answer(prompt, _engine):
            calls.append(prompt)
            if "후보 단계에서 '말없이 넘어간 것'" in prompt:
                return json.dumps({"silent": [{"topic":"일정", "proposal_quote":"일정을 금요일로 제안합니다.",
                    "question_quote":"다른 의견 있으세요?", "transition_quote":"다음은 예산입니다.",
                    "established_basis":"제안과 의견 질문이 있었습니다.",
                    "not_established_basis":"확정·찬성 발언은 없습니다.",
                    "check_message":"일정은 이대로 정한 것으로 알고 진행해도 될까요?", "ids":[1]}]}, ensure_ascii=False)
            return json.dumps({"discussion":[{"text":"일정 제안", "ids":[1]}]}, ensure_ascii=False)
        minutes.ensure_decisions(folder, answer)
        result = (folder / "결정할 것.md").read_text(encoding="utf-8")
        self.assertEqual(2, len(calls))
        self.assertIn("### 일정 (00:00:10)", result)

    def test_verified_silent_candidate_is_preserved_when_decision_model_omits_it(self):
        folder = self.root / "silent-candidate-fallback"
        folder.mkdir()
        (folder / "정리본.md").write_text(
            "## 말없이 넘어간 것 (사람마다 다르게 알 수 있음)\n- [00:00:10] 일정\n", encoding="utf-8")
        (folder / "전사.txt").write_text(
            "[00:00:10] 말한 사람 1: 일정을 금요일로 제안합니다.\n"
            "[00:00:20] 말한 사람 1: 다른 의견 있으세요?\n"
            "[00:00:30] 말한 사람 1: 다음은 예산입니다.\n", encoding="utf-8")
        candidate = {"kind":"말없이 넘어감", "content":"일정", "proposal_quote":"일정을 금요일로 제안합니다.",
                     "question_quote":"다른 의견 있으세요?", "transition_quote":"다음은 예산입니다."}
        minutes.ensure_decisions(folder, lambda *_: json.dumps({"discussion":[{"text":"일정", "ids":[1]}]}, ensure_ascii=False),
                                 silent_candidates=[candidate, {**candidate, "extract_pass":2}])
        result = (folder / "결정할 것.md").read_text(encoding="utf-8")
        self.assertIn("### 일정 (00:00:10)", result)
        self.assertEqual(1, result.count("### 일정 (00:00:10)"))

    def test_unknown_minutes_section_bullet_is_numbered_and_preserved(self):
        folder = self.root / "unknown-section"
        folder.mkdir()
        (folder / "정리본.md").write_text("## 새 절 이름\n- [00:00:10] 이 줄도 분류 대상\n", encoding="utf-8")
        (folder / "전사.txt").write_text("[00:00:10] 말한 사람 1: 이 줄도 분류 대상입니다.\n", encoding="utf-8")
        prompts = []
        def answer(prompt, _engine):
            prompts.append(prompt)
            return "{}"
        minutes.ensure_decisions(folder, answer)
        result = (folder / "결정할 것.md").read_text(encoding="utf-8")
        self.assertIn("1. [새 절 이름]", prompts[0])
        self.assertIn("이 줄도 분류 대상", result)

if __name__ == "__main__":
    unittest.main()
