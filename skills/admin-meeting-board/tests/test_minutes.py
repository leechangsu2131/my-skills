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
            if '검증된 구간 후보' in prompt:
                return '{"minutes":"# 회의 정리\\n\\n## 정한 것\\n- [00:00:08] 협의 일정을 다음 주에 정한다.","dropped":[]}'
            return '[{"line":1,"result":"모름","fix":"","evidence":"00:00:08","section":"확인 필요한 것"}]'
        output = minutes.run(self.source, delegate_fn=fake, data_root=self.root / "out")
        result = (output / "정리본.md").read_text(encoding="utf-8")
        self.assertIn("확인 필요한 것", result)
        self.assertIn("[확인 필요]", result)
        self.assertEqual(3, len(calls))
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
            if '검증된 구간 후보' in prompt:
                return '{"minutes":"# 정리","dropped":[]}'
            return '[]'
        output = minutes.run(long_source, delegate_fn=resumed, data_root=self.root / "resume")
        self.assertEqual(1, count["candidate"])  # 첫 구간 JSON을 불러왔으므로 나머지만 새 호출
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
            if '검증된 구간 후보' in prompt:
                return '{"minutes":"# 정리","dropped":[]}'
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

    def test_failed_transcription_stops_before_ai(self):
        audio = self.root / "bad.wav"
        audio.write_bytes(b"fake")
        with self.assertRaisesRegex(RuntimeError, "실패 이유"):
            minutes.run(audio, transcribe_fn=lambda *_: {"status":"실패", "reason":"실패 이유"}, data_root=self.root / "out")


if __name__ == "__main__":
    unittest.main()
