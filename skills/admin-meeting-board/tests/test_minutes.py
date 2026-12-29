import tempfile
import unittest
import importlib.util
from pathlib import Path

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

    def test_draft_then_different_engine_review_and_uncertainty(self):
        calls = []

        def fake_delegate(prompt, engine):
            calls.append((prompt, engine))
            if engine == "codex":
                return "# 회의 정리\n\n## 정한 것\n- [00:00:08] 협의 일정을 다음 주에 정하기로 했다.\n- [00:00:08] 다음 주 담당자가 보고서를 낸다.\n"
            return '[{"line":1,"result":"틀림","fix":"[00:00:08] 협의 일정을 다음 주에 논의한다.","evidence":"00:00:08"},{"line":2,"result":"모름","evidence":""}]'

        output = minutes.run(self.source, delegate_fn=fake_delegate, data_root=self.root / "out")
        result = (output / "정리본.md").read_text(encoding="utf-8")
        report = (output / "점검.md").read_text(encoding="utf-8")
        self.assertEqual(["codex", "agy"], [engine for _, engine in calls])
        self.assertIn("[확인 필요]", result)
        self.assertIn("[00:00:08] 협의 일정을 다음 주에 논의한다.", result)
        self.assertIn("| 1 | 틀림 | 00:00:08 | 고침 |", report)
        self.assertIn("전사.txt", [path.name for path in output.iterdir()])

    def test_resume_uses_saved_draft_after_checker_failure(self):
        output = minutes._minutes_dir(self.source, None, self.root / "out")
        output.mkdir(parents=True)
        (output / "전사.txt").write_text(self.source.read_text(encoding="utf-8"), encoding="utf-8")
        (output / "정리본-초안.md").write_text("# 회의\n- [00:00:08] 협의 일정을 논의했다.\n", encoding="utf-8")
        calls = []

        def fake_delegate(prompt, engine):
            calls.append(engine)
            if engine == "agy":
                raise RuntimeError("검토 연결 실패")
            self.fail("저장된 초안을 다시 부르면 안 됩니다.")

        with self.assertRaisesRegex(RuntimeError, "검토 연결 실패"):
            minutes.run(self.source, delegate_fn=fake_delegate, data_root=self.root / "out")
        self.assertEqual(["agy"], calls)

    def test_transcription_failure_returns_nonzero_without_ai(self):
        audio = self.root / "meeting.wav"
        audio.write_bytes(b"fake")
        calls = []

        def bad_transcribe(source, out):
            calls.append("transcribe")
            return {"status": "확인 필요", "reason": "끝부분 확인 필요"}

        with self.assertRaisesRegex(RuntimeError, "끝부분 확인 필요"):
            minutes.run(audio, transcribe_fn=bad_transcribe,
                        delegate_fn=lambda *args: calls.append("ai"), data_root=self.root / "out")
        self.assertEqual(["transcribe"], calls)


if __name__ == "__main__":
    unittest.main()
