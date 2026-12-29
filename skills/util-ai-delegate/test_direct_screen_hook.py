from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("direct_screen_hook", HERE / "direct_screen_hook.py")
hook = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(hook)


def payload(command: str, tool: str = "Bash", **extra):
    return {"hook_event_name": "PreToolUse", "tool_name": tool,
            "tool_input": {"command": command}, "cwd": extra.pop("cwd", "."),
            "session_id": "test-session", **extra}


class DirectScreenHookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, command, tool="Bash", **extra):
        state = extra.pop("state_dir", self.root / "state")
        obj = payload(command, tool, cwd=str(self.root), **extra)
        return hook.main(json.dumps(obj), state)

    def test_file_script_debugger_and_neis_denied(self):
        script = self.root / "run.py"
        script.write_text("import requests\nurl='http://localhost:9222/json/version'\nrequests.get(url)\nsite='https://neis.go.kr'\n", encoding="utf-8")
        result = json.loads(self.run_hook("python run.py"))
        self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("delegate.py run --engine agy --full --once --prompt-file", result["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertTrue(self.run_hook("py -3.11 run.py"))

    def test_neighbor_import_and_shell_variable_path(self):
        folder = self.root / "folder"; folder.mkdir()
        (folder / "nx.py").write_text("import requests\nurl='http://127.0.0.1:9222/json/version'\nrequests.get(url)\nsite='https://neis.go.kr'", encoding="utf-8")
        (folder / "k1.py").write_text("import sys,json; sys.path.insert(0, sys.argv[1]); from nx import *\n", encoding="utf-8")
        self.assertTrue(self.run_hook(f'cd "{self.root}"; S="{folder}"; PYTHONIOENCODING=utf-8 timeout 40 python $S/k1.py $S | tr x y'))
        h3 = folder / "h3.py"
        h3.write_text("import requests\nurl='http://127.0.0.1:9222/json/version'; requests.get(url)\nsite='https://neis.go.kr'", encoding="utf-8")
        self.assertTrue(self.run_hook(f'S="{folder}"\npython "$S/h3.py" "$S"'))
        self.assertTrue(self.run_hook(f'& "{sys.executable}" "{h3}" "{folder}"', "PowerShell"))

    def test_command_exemptions_apply_to_one_execution_only(self):
        script = self.root / "run.py"
        script.write_text("import requests\nrequests.get('http://localhost:9222/json/version')\nsite='https://neis.go.kr'", encoding="utf-8")
        self.assertTrue(self.run_hook(f"python skills/util-ai-delegate/delegate.py accounts; python '{script}'"))
        self.assertTrue(self.run_hook(f"python -m pytest -q; python '{script}'"))

    def test_inline_and_heredoc_block(self):
        self.assertTrue(self.run_hook("python -c \"connect_over_cdp('http://localhost:9222'); open('https://hitalk')\""))
        cmd = "python - <<'PY'\nimport requests\nurl='http://localhost:9223'; requests.get(url); site='https://cpr.core.Platform'\nPY"
        self.assertTrue(self.run_hook(cmd))

    def test_create_script_with_heredoc_then_execute(self):
        cmd = "cat > fresh.py <<'PY'\nimport requests\nurl='http://localhost:9222'; requests.get(url); site='https://neis.go.kr'\nPY\npython fresh.py"
        self.assertTrue(self.run_hook(cmd))

    def test_powershell_and_each_domain_marker(self):
        script = self.root / "a.js"
        script.write_text("connect_over_cdp('http://localhost:9222'); fetch('https://hiclass.net')", encoding="utf-8")
        self.assertTrue(self.run_hook(f"node '{script}'", "PowerShell"))

    def test_chief_override_logs_phrase_session_only(self):
        script = self.root / "run.py"
        script.write_text("import requests\nurl='http://localhost:9222/json'; requests.get(url); site='neis.go.kr'", encoding="utf-8")
        state = self.root / "state"
        self.assertEqual(self.run_hook(f"CHIEF_DIRECT_OK=\"선생님 말씀 그대로\"; python '{script}'", state_dir=state), "")
        row = json.loads((state / "screen_ok.jsonl").read_text(encoding="utf-8"))
        self.assertEqual(row, {"time": row["time"], "phrase": "선생님 말씀 그대로", "session_id": "test-session"})
        self.assertNotIn("python", (state / "screen_ok.jsonl").read_text(encoding="utf-8"))

    def test_exemptions(self):
        script = self.root / "run.py"; script.write_text("import requests\nurl='http://localhost:9222/json'; requests.get(url); site='neis.go.kr'", encoding="utf-8")
        for cmd in ["python skills/util-ai-delegate/delegate.py run", "python foreman.py",
                    "python -m pytest", "python -m unittest", "node --test", "grep 9222 file",
                    "cat file", "sed -n '1,2p' file", "git status", "gh issue list",
                    "Read file", "curl http://localhost:9222/json/list", "cat > note.md <<'EOF'\n9222 neis.go.kr\nEOF"]:
            with self.subTest(cmd=cmd): self.assertEqual(self.run_hook(cmd), "")

    def test_subagent_other_tool_and_invalid_input_pass(self):
        script = self.root / "run.py"; script.write_text("import requests\nurl='http://localhost:9222/json'; requests.get(url); site='neis.go.kr'", encoding="utf-8")
        self.assertEqual(self.run_hook(f"python '{script}'", agent_type="worker"), "")
        self.assertEqual(self.run_hook(f"python '{script}'", "Read"), "")
        self.assertEqual(hook.main("{bad", self.root), "")

    def test_oversized_source_and_unknown_variable_pass(self):
        (self.root / "huge.py").write_text("#" + "x" * hook.LIMIT + "\nurl='9222'; site='neis.go.kr'", encoding="utf-8")
        self.assertEqual(self.run_hook("python huge.py"), "")
        self.assertEqual(self.run_hook("python $UNRESOLVED/run.py"), "")

    def test_document_heredoc_and_port_text_without_connection_pass(self):
        self.assertEqual(self.run_hook("python - <<'E'\n# 9222 neis.go.kr\nE"), "")
        self.assertEqual(self.run_hook("cat > note.md <<'EOF'\n9222 neis.go.kr\nEOF"), "")
        script = self.root / "note.py"
        script.write_text("url='http://localhost:9222/json'; site='https://neis.go.kr'", encoding="utf-8")
        self.assertEqual(self.run_hook(f"python '{script}'"), "")

    def test_relative_import_does_not_open_a_hole(self):
        (self.root / "rel.py").write_text("from . import nx\nimport requests\nrequests.get('http://localhost:9222/json')\nsite='https://neis.go.kr'\n", encoding="utf-8")
        self.assertTrue(self.run_hook("python rel.py"))

    def test_always_on_tools_pass_but_neis_skills_do_not(self):
        body = "import requests\nrequests.get('http://localhost:9222/json')\nsite='https://neis.go.kr'\n"
        for skill, blocked in (("teacherlesson-assistant", False), ("util-bat-launcher", False), ("admin-neis-bot", True)):
            folder = self.root / "skills" / skill; folder.mkdir(parents=True)
            (folder / "a.py").write_text(body, encoding="utf-8")
            self.assertEqual(bool(self.run_hook(f"python skills/{skill}/a.py")), blocked, skill)

    def test_real_stdin_process_output(self):
        script = self.root / "run.py"; script.write_text("import requests\nurl='http://localhost:9222/json'; requests.get(url); site='neis.go.kr'", encoding="utf-8")
        obj = payload(f"python '{script}'", cwd=str(self.root))
        proc = subprocess.run([sys.executable, str(HERE / "direct_screen_hook.py")], input=json.dumps(obj),
                              text=True, capture_output=True, encoding="utf-8", cwd=self.root, timeout=10,
                              env={k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")})
        output = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(output["hookSpecificOutput"]["hookEventName"], "PreToolUse")
        self.assertEqual(output["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("로컬 작업자", output["hookSpecificOutput"]["permissionDecisionReason"])


if __name__ == "__main__":
    unittest.main()
