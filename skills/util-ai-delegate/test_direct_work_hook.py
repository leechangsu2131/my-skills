import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import direct_work_hook as hook


def payload(tool, command, cwd, session="session-test", **extra):
    return {"hook_event_name": "PostToolUse", "session_id": session, "tool_name": tool,
            "tool_input": {"command": command}, "cwd": str(cwd), "duration_ms": 30000, **extra}


class DirectWorkHookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shell = shutil.which("bash")
        if not cls.shell:
            candidate = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git" / "bin" / "bash.exe"
            if candidate.is_file():
                cls.shell = str(candidate)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "repo"
        self.root.mkdir()
        self.sub = self.root / "sub"
        self.sub.mkdir()
        self.github = Path(self.temp.name) / "Documents" / "GitHub"
        self.github.mkdir(parents=True)
        self.old_github = hook.GITHUB_ROOT
        hook.GITHUB_ROOT = self.github
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.email", "hook@example.test"], check=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.name", "Hook Test"], check=True)
        (self.root / "seed.py").write_text("seed\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "seed.py"], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-qm", "seed"], check=True)
        self.state = {"files": {}}

    def tearDown(self):
        hook.GITHUB_ROOT = self.old_github
        self.temp.cleanup()

    def run_bash(self, command, **extra):
        if not self.shell:
            self.skipTest("Bash/Git Bash not installed")
        subprocess.run([self.shell, "-lc", command], cwd=self.root, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        start = time.time()
        result = hook._increment(payload("Bash", command, self.root, **extra), self.state, time.time())
        elapsed = time.time() - start
        return result, elapsed

    def test_heredoc_cd_and_30_lines(self):
        command = "cd sub; mkdir -p src; cat > src/A.kt <<'E'\n" + "\n".join(f"line{i}" for i in range(30)) + "\nE"
        (count, files), elapsed = self.run_bash(command)
        self.assertEqual(count, 30)
        self.assertEqual(Path(files[0]).name.casefold(), "a.kt")
        self.assertLess(elapsed, 1)

    def test_python_joined_filename_write_bytes(self):
        command = "python - <<'PY'\nfrom pathlib import Path\nK = r'" + str(self.root) + "'\nPath(K + '/B.kt').write_bytes(('\\n'.join('x' for _ in range(7))).encode())\nPY"
        (count, files), elapsed = self.run_bash(command)
        self.assertEqual(count, min(7, len(command.splitlines())))
        self.assertEqual(Path(files[0]).name.casefold(), "b.kt")
        self.assertLess(elapsed, 1)

    def test_temp_script_then_read_only_repo(self):
        temp_path = Path(self.temp.name) / "outside"
        command = f"S='{temp_path}'; mkdir -p \"$S\"; cat > \"$S/cut.py\" <<'E'\n" + "\n".join("x" for _ in range(80)) + "\nE"
        self.assertEqual(self.run_bash(command)[0][0], 0)
        command = f"python -c \"from pathlib import Path; Path(r'{self.root}/seed.py').read_text()\" cut.py"
        self.assertEqual(self.run_bash(command)[0][0], 0)

    def test_redirect_build_pull_and_other_session_file(self):
        (self.root / "x.py").write_text("print(1)\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "x.py"], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-qm", "script"], check=True)
        command = "python x.py > logs.txt 2>&1"
        self.assertEqual(self.run_bash(command)[0][0], 0)
        command = "python -m py_compile x.py"
        self.assertEqual(self.run_bash(command)[0][0], 0)
        # Run an actual local pull: git changes have no matching command filename.
        remote = Path(self.temp.name) / "remote.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(self.root), str(remote)], check=True)
        subprocess.run(["git", "-C", str(self.root), "remote", "add", "origin", str(remote)], check=True)
        subprocess.run(["git", "-C", str(self.root), "push", "-qu", "origin", "HEAD"], check=True)
        command = "git pull"
        self.assertEqual(self.run_bash(command)[0][0], 0)
        (self.root / "Other.py").write_text("other\n", encoding="utf-8")
        command = "python -c 'print(1)'"
        self.assertEqual(self.run_bash(command)[0][0], 0)

    def test_no_code_filename_returns_fast(self):
        start = time.time()
        self.assertEqual(hook._increment(payload("Bash", "echo ready", self.root), self.state, time.time())[0], 0)
        self.assertLess(time.time() - start, 0.3)

    def test_repeated_same_file_counts_increment_only(self):
        command = "cat > repeated.py <<'E'\na\nb\nE"
        self.assertEqual(self.run_bash(command)[0][0], 2)
        command = "cat >> repeated.py <<'E'\nc\nd\ne\nE"
        self.assertEqual(self.run_bash(command)[0][0], 3)

    def test_alert_saves_file_baseline_for_next_command(self):
        state_dir = Path(self.temp.name) / "alert-state"
        command = "cat > alert.py <<'E'\n" + "\n".join(f"line{i}" for i in range(21)) + "\nE"
        subprocess.run([self.shell, "-lc", command], cwd=self.root, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        result = hook.main(json.dumps(payload("Bash", command, self.root, session="alert")), state_dir)
        self.assertIn("21", result)
        command = "cat >> alert.py <<'E'\nnew1\nnew2\nE"
        subprocess.run([self.shell, "-lc", command], cwd=self.root, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        hook.main(json.dumps(payload("Bash", command, self.root, session="alert")), state_dir)
        saved = json.loads((state_dir / "alert.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["lines"], 23)

    def test_commit_resets_baseline_for_first_followup_edit(self):
        state_dir = Path(self.temp.name) / "commit-state"
        command = "cat > committed.py <<'E'\nfirst\nsecond\nthird\nfourth\nE"
        subprocess.run([self.shell, "-lc", command], cwd=self.root, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        hook.main(json.dumps(payload("Bash", command, self.root, session="commit")), state_dir)
        subprocess.run(["git", "add", "committed.py"], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "commit baseline"], cwd=self.root, check=True)
        command = "cat >> committed.py <<'E'\nthird\nfourth\nE"
        subprocess.run([self.shell, "-lc", command], cwd=self.root, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        hook.main(json.dumps(payload("Bash", command, self.root, session="commit")), state_dir)
        saved = json.loads((state_dir / "commit.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(saved["lines"], 5)

    def test_powershell_real_set_content(self):
        shell = shutil.which("powershell") or shutil.which("pwsh")
        if not shell:
            self.skipTest("PowerShell not installed")
        command = "Set-Content -Path 'powershell_test.py' -Value @'\n" + "\n".join(f"line{i}" for i in range(12)) + "\n'@"
        subprocess.run([shell, "-NoProfile", "-Command", command], cwd=self.root, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        start = time.time()
        count, _ = hook._increment(payload("PowerShell", command, self.root), self.state, time.time())
        elapsed = time.time() - start
        self.assertEqual(count, 12)
        self.assertLess(elapsed, 1)

    def test_unicode_name_and_github_folder_from_command(self):
        external = self.github / "한글 저장소"
        external.mkdir()
        subprocess.run(["git", "init", "-q", str(external)], check=True)
        subprocess.run(["git", "-C", str(external), "config", "user.email", "hook@example.test"], check=True)
        subprocess.run(["git", "-C", str(external), "config", "user.name", "Hook Test"], check=True)
        (external / "base.py").write_text("base\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(external), "add", "base.py"], check=True)
        subprocess.run(["git", "-C", str(external), "commit", "-qm", "seed"], check=True)
        (external / "한글 파일.py").write_text("a\nb\nc\n", encoding="utf-8")
        command = f"python 'Documents/GitHub/한글 저장소/한글 파일.py'\n# 파일 이름이 명령에 포함됨\n# 두 줄"
        with patch.object(hook, "GITHUB_ROOT", self.github):
            count, files = hook._increment(payload("Bash", command, self.root), {"files": {}}, time.time())
        self.assertEqual(count, 3)
        self.assertEqual(Path(files[0]).name, "한글 파일.py")

    def test_threshold_boundaries_and_invalid_input(self):
        state_dir = Path(self.temp.name) / "state"
        # Exercise existing Edit/Write alert thresholds, independent of shell git accounting.
        source = self.github / "boundary.py"
        source.write_text("", encoding="utf-8")
        obj = {"hook_event_name": "PostToolUse", "session_id": "boundary", "tool_name": "Write",
               "tool_input": {"file_path": str(source), "content": "\n".join("x" for _ in range(20))}}
        self.assertEqual(hook.main(json.dumps(obj), state_dir), "")
        obj["tool_input"]["content"] = "x"
        self.assertIn("21", hook.main(json.dumps(obj), state_dir))
        obj["tool_input"]["content"] = "\n".join("x" for _ in range(99))
        self.assertEqual(hook.main(json.dumps(obj), state_dir), "")
        obj["tool_input"]["content"] = "x"
        self.assertIn("121", hook.main(json.dumps(obj), state_dir))
        self.assertEqual(hook.main("{broken", state_dir), "")

    def test_edit_write_notebook_and_subagent_behavior(self):
        source = self.github / "edit.py"
        edit = {"tool_name": "Edit", "tool_input": {"file_path": str(source),
                "old_string": "a\nb\nc", "new_string": "x\ny\nz"}}
        self.assertEqual(hook._increment(edit)[0], 6)
        write = {"tool_name": "Write", "tool_input": {"file_path": str(self.github / "notes.md"), "content": "a\nb"}}
        self.assertEqual(hook._increment(write)[0], 0)
        outside = {"tool_name": "Write", "tool_input": {"file_path": str(Path(self.temp.name) / "outside.py"), "content": "x"}}
        self.assertEqual(hook._increment(outside)[0], 0)
        notebook = {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": str(self.github / "edit.ipynb"), "new_source": "x\ny"}}
        self.assertEqual(hook._increment(notebook)[0], 0)
        state_dir = Path(self.temp.name) / "subagent-state"
        obj = {"hook_event_name": "PostToolUse", "session_id": "child", "tool_name": "Write",
               "tool_input": {"file_path": str(source), "content": "x"}, "agent_id": "child"}
        self.assertEqual(hook.main(json.dumps(obj), state_dir), "")
        self.assertFalse(list(state_dir.glob("*.json")))


if __name__ == "__main__":
    unittest.main()
