import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from direct_work_hook import _increment, main


ROOT = Path.home() / "Documents" / "GitHub" / "my-skills-hook-test-한글"


def payload(tool, tool_input, session="session-test", **extra):
    return {"hook_event_name": "PostToolUse", "session_id": session,
            "tool_name": tool, "tool_input": tool_input, **extra}


class DirectWorkHookTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.state = Path(self.temp.name)
        self.code = str(ROOT / "예제.kt")

    def tearDown(self):
        self.temp.cleanup()

    def run_hook(self, obj):
        return main(json.dumps(obj, ensure_ascii=False), self.state)

    def test_heredoc_kt_body_counted(self):
        command = f"cat > '{self.code}' <<'E'\nclass App {{}}\nfun main() {{}}\nE"
        count, files = _increment(payload("Bash", {"command": command}))
        self.assertEqual(count, 2)
        self.assertEqual(files, [str(Path(self.code).resolve())])

    def test_python_write_text_counted(self):
        command = f"Path(r'{self.code}').write_text('one\\ntwo\\nthree')"
        self.assertEqual(_increment(payload("Bash", {"command": command}))[0], 3)

    def test_python_write_bytes_and_open_counted(self):
        command = f"Path(r'{self.code}').write_bytes(b'one\\ntwo')"
        self.assertEqual(_increment(payload("Bash", {"command": command}))[0], 2, repr(command))
        command = f"open(r'{self.code}', 'w').write('one\\ntwo\\nthree\\nfour')"
        self.assertEqual(_increment(payload("Bash", {"command": command}))[0], 4)

    def test_sed_in_place_and_tee_counted(self):
        self.assertEqual(_increment(payload("Bash", {"command": f"sed -i 's/a/b/' '{self.code}'"}))[0], 1)
        command = f"tee '{self.code}' <<'EOF'\nfirst\nsecond\nEOF"
        self.assertEqual(_increment(payload("Bash", {"command": command}))[0], 2)

    def test_edit_three_lines_counted(self):
        self.assertEqual(_increment(payload("Edit", {"file_path": self.code,
            "old_string": "a\nb\nc", "new_string": "x\ny\nz"}))[0], 6)

    def test_markdown_not_counted(self):
        self.assertEqual(_increment(payload("Write", {"file_path": str(ROOT / "notes.md"),
            "content": "one\ntwo"}))[0], 0)

    def test_scratchpad_outside_github_not_counted(self):
        self.assertEqual(_increment(payload("Write", {"file_path": str(Path(tempfile.gettempdir()) / "x.py"),
            "content": "one"}))[0], 0)

    def test_read_command_not_counted(self):
        self.assertEqual(_increment(payload("Bash", {"command": f"cat '{self.code}'"}))[0], 0)

    def test_threshold_crosses_20_once(self):
        self.assertEqual(self.run_hook(payload("Write", {"file_path": self.code,
            "content": "\n".join("x" for _ in range(20))})), "")
        result = self.run_hook(payload("Write", {"file_path": self.code, "content": "x"}))
        self.assertIn('"hookEventName": "PostToolUse"', result)
        self.assertIn("21줄", result)

    def test_repeat_alert_after_100_more_lines(self):
        self.run_hook(payload("Write", {"file_path": self.code, "content": "\n".join("x" for _ in range(21))}))
        self.assertEqual(self.run_hook(payload("Write", {"file_path": self.code,
            "content": "\n".join("x" for _ in range(99))})), "")
        self.assertIn("121줄", self.run_hook(payload("Write", {"file_path": self.code, "content": "x"})))

    def test_invalid_json_silent(self):
        self.assertEqual(main("{broken", self.state), "")

    def test_unicode_filename(self):
        name = str(ROOT / "한글 경로.ts")
        self.assertEqual(_increment(payload("Write", {"file_path": name, "content": "a\nb"}))[0], 2)

    def test_subagent_ignored(self):
        self.assertEqual(self.run_hook(payload("Write", {"file_path": self.code, "content": "x"}, agent_id="child")), "")
        self.assertFalse(list(self.state.glob("*.json")))

    def test_powershell_set_content_counts_body(self):
        command = f"Set-Content -Path '{self.code}' -Value @'\nline 1\nline 2\n'@"
        self.assertEqual(_increment(payload("PowerShell", {"command": command}))[0], 2)


if __name__ == "__main__":
    unittest.main()
