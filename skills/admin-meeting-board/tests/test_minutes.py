import tempfile
import unittest
import importlib.util
from pathlib import Path
from types import SimpleNamespace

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
        self.assertEqual(5, len(calls))
        self.assertTrue((output / "구간" / "001.json").exists())

    def test_chunk_overlap_keeps_transcript_at_boundaries(self):
        text = "\n".join(f"[{h:02}:{m:02}:00] 말" for h, m in [(0, 0), (0, 12), (0, 13), (0, 24)])
        parts = minutes._chunks(text)
        self.assertEqual(2, len(parts))
        self.assertTrue("00:12:00" in parts[0] and "00:12:00" in parts[1])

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
        chunk = "[01:53:59] 행사 때는 전담 수업을 하지 않는 쪽으로 정리하겠습니다."
        actual_time = minutes._quote_time(chunk, "행사 때는 전담 수업을 하지 않는 쪽으로 정리하겠습니다.")
        self.assertEqual("01:53:59", actual_time)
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
        draft = "## 확인 필요한 것\n" + "".join(f"- [{i:02}:00:00] 확인 {i}\n" for i in range(7))
        removed = []
        capped = minutes._cap_sections(draft, removed)
        self.assertEqual(5, capped.count("- ["))
        self.assertEqual(2, len(removed))

    def test_candidate_reference_supplies_timestamp_and_canonical_heading(self):
        numbered = [{"id":1,"time":"00:12:34","verified":True}]
        fixed = minutes._materialize_candidate_times(
            "## 정함\n- 일정이 정해졌다. [후보:1]\n", numbered)
        fixed = minutes._normalize_draft(fixed)
        self.assertIn("## 정한 것", fixed)
        self.assertIn("[00:12:34] 일정이 정해졌다.", fixed)

    def test_fuzzy_transcript_is_not_inferred_and_unanimous_needs_clear_context(self):
        candidate_prompt = minutes._candidate_prompt("[00:30:33] 말이 끊긴 전사", 1, 1)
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
            {"time":"00:30:33", "topic":"개학식·시업식 수업 시수", "likely_decision_or_followup":True},
            {"time":"00:31:00", "topic":"다른 흐린 자리", "likely_decision_or_followup":False},
        ])
        self.assertEqual(1, len(lines))
        self.assertIn("[00:30:33] 개학식·시업식 수업 시수: 무슨 이야기였고 결론이 잘 안 들림", lines[0])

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


if __name__ == "__main__":
    unittest.main()
