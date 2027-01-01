import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import direct_work_hook as hook

HERE = Path(__file__).resolve().parent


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
        self.action_state = Path(self.temp.name) / "action-state"
        # 윈도우 부하 때 git 실행이 1초를 넘겨도 시험이 빈 결과를 받지 않게(운영 기본 1초는 그대로).
        self._real_git = hook._git
        hook._git = lambda args, cwd, timeout=5.0: self._real_git(args, cwd, max(timeout, 5.0))

    def tearDown(self):
        hook._git = self._real_git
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
        self.assertLess(elapsed, 5)

    def test_python_joined_filename_write_bytes(self):
        command = "python - <<'PY'\nfrom pathlib import Path\nK = r'" + str(self.root) + "'\nPath(K + '/B.kt').write_bytes(('\\n'.join('x' for _ in range(7))).encode())\nPY"
        (count, files), elapsed = self.run_bash(command)
        self.assertEqual(count, min(7, len(command.splitlines())))
        self.assertEqual(Path(files[0]).name.casefold(), "b.kt")
        self.assertLess(elapsed, 5)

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

    def test_state_reader_retries_permission_errors_and_keeps_saved_data(self):
        target = self.root / "state.json"
        target.write_text('{"lines": 9, "files": {}}', encoding="utf-8")
        original = Path.read_text
        calls = {"n": 0}

        def read(path, *args, **kwargs):
            if path == target and calls["n"] < 2:
                calls["n"] += 1
                raise PermissionError("brief lock")
            return original(path, *args, **kwargs)

        with patch.object(Path, "read_text", read), patch.object(hook.time, "sleep", lambda _: None):
            state = hook._read_state(target)
        self.assertEqual(state["lines"], 9)
        self.assertEqual(calls["n"], 2)
        self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["lines"], 9)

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
        self.assertLess(elapsed, 5)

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

    def test_browser_e2e_commands_alert_first_then_every_fifth(self):
        scripts = {
            "run_batch.js": "const { chromium } = require('playwright'); chromium.launch();",
            "e2e/w3d_guest_first.js": "const { chromium } = require('playwright'); chromium.launch();",
            "scripts/w3d_rtext_test.cjs": "const { chromium } = require('playwright'); chromium.launch();",
        }
        for rel, source in scripts.items():
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
        outside = Path(self.temp.name) / "자료" / "S2" / "one.cjs"
        outside.parent.mkdir(parents=True)
        outside.write_text("const { chromium } = require('playwright'); chromium.launch();", encoding="utf-8")
        commands = [
            'node run_batch.js "<폴더>/hp187" 42200 ... w3d_limit w3d_guest_flow',
            "timeout 50 node e2e/w3d_guest_first.js",
            'node -r "pwhook.cjs" scripts/w3d_rtext_test.cjs',
            f'timeout 75 node "{outside}" "<폴더>"',
        ]
        results = []
        for index in range(10):
            result = hook.main(json.dumps(payload("Bash", commands[index % 4], self.root,
                                                    session="browser-actions")), self.action_state)
            results.append(bool(result))
            if index in (0, 5):
                self.assertIn("브라우저·e2e 시험", result)
                self.assertIn("delegate.py run --engine agy", result)
                self.assertIn("이어받지 말고 다른 작업자에게", result)
            else:
                self.assertEqual(result, "")
        self.assertEqual(results, [True, False, False, False, False, True, False, False, False, False])

    def test_realistic_commands_detected_without_any_script_files(self):
        work = Path(self.temp.name) / "Documents" / "x"
        commands = [
            'WW=$(cygpath -m "$USERPROFILE/Documents/x"); export NODE_PATH="$WW/hp187/e2e/node_modules"; cd "$WW/C1"; CONCURRENCY=2 node run_batch.js "$WW/hp187" 42200 "$WW/C1/r2" w3d_limit w3d_floating_block 2>&1',
            'cd "$WW/hp187"; for f in w3d_guest_first w3d_guest_deleted; do echo "== $f"; timeout 50 node e2e/$f.js 2>&1 | tail -5; done',
            'timeout 75 node "$WW/S2/one.cjs" "$WW/hp187"',
            '(timeout 110 node test_1_matrix.cjs > m1.log 2>&1; echo "matrix exit=$?") &',
            'for f in w3d_rtext_test.cjs; do (o=$(timeout 150 node -r "$WW/C1/pwhook.cjs" scripts/$f 2>&1); echo "$f exit=$?") & done; wait',
            'Set-Location $w; $env:NODE_PATH="$w\\node_modules"; node e2e\\w3d_limit.js',
            'npx playwright test e2e/site.test.js',
        ]
        for command in commands:
            with self.subTest(command=command):
                started = time.perf_counter()
                self.assertEqual(hook._direct_action(command, self.root), "test")
                self.assertLess(time.perf_counter() - started, 1)

    def test_merge_and_non_command_text_boundaries(self):
        for command in ("git merge-tree HEAD topic", "git merge-base HEAD topic", "git merge main"):
            self.assertIsNone(hook._direct_action(command, self.root))
        for command in (
            'grep -n "gh pr merge" docs/x.md', 'rg "foreman.py finish"',
            'cat docs/x.md', 'sed -n "gh pr merge" docs/x.md',
            "python - <<'E'\ngh pr merge 12\nnode e2e/nope.js\nE",
            'echo "gh pr merge 12"; node -e "console.log(1)"',
        ):
            self.assertIsNone(hook._direct_action(command, self.root), command)
        self.assertEqual(hook._direct_action('python -u "C:/x/foreman.py" finish topic', self.root), "merge")
        self.assertEqual(hook._direct_action('python -h -c "print(1)"; python -u "C:/x/foreman.py" finish topic', self.root), "merge")
        self.assertIsNone(hook._direct_action('python -u "C:/x/foreman.py" finish --help', self.root))
        self.assertIsNone(hook._direct_action('echo -h; python -u "C:/x/foreman.py" finish --no-merge', self.root))

    def test_direct_merge_alerts_each_time_and_ignores_help_or_no_merge(self):
        for command in ("python -u skills/util-worker-foreman/foreman.py finish 홈페이지 187 --worker 168",
                        "gh pr merge 345", "glab mr merge 12",
                        "curl -X PUT https://example.test/projects/1/merge_requests/7/merge"):
            result = hook.main(json.dumps(payload("Bash", command, self.root, session="merge-actions")), self.action_state)
            self.assertIn("합치기", result)
            self.assertIn("해당 작업자", result)
            self.assertIn("이어받지 말고 다른 작업자에게", result)
        for command in ("python foreman.py finish --help", "python foreman.py finish 홈페이지 187 --no-merge"):
            self.assertEqual(hook.main(json.dumps(payload("Bash", command, self.root,
                                                          session="merge-actions")), self.action_state), "")

    def test_merge_alert_survives_session_lock_timeout(self):
        command = "gh pr merge 345"
        with patch.object(hook, "_locked_session", return_value=""):
            result = hook.main(json.dumps(payload("Bash", command, self.root, session="locked-merge")), self.action_state)
        self.assertIn("합치기", result)
        self.assertIn("해당 작업자", result)

    def test_simultaneous_hook_processes_keep_all_line_counts(self):
        source_root = self.github / "race-repo"
        source_root.mkdir()
        state_dir = Path(self.temp.name) / "race-state"
        runner = Path(self.temp.name) / "run_hook.py"
        runner.write_text(
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "import direct_work_hook as hook\n"
            "hook.GITHUB_ROOT = Path(os.environ['HOOK_GITHUB_ROOT'])\n"
            "root = hook.GITHUB_ROOT\n"
            "for i in range(12):\n"
            " p = root / f'{sys.argv[1]}-{i}.py'\n"
            " content = '\\n'.join(['x'] * 25)\n"
            " obj = {'hook_event_name':'PostToolUse','session_id':'race','tool_name':'Write','tool_input':{'file_path':str(p),'content':content}}\n"
            " hook.main(json.dumps(obj), Path(os.environ['HOOK_STATE_DIR']))\n",
            encoding="utf-8",
        )
        env = {**os.environ, "PYTHONPATH": str(HERE), "HOOK_GITHUB_ROOT": str(source_root),
               "HOOK_STATE_DIR": str(state_dir)}
        processes = [subprocess.Popen([sys.executable, str(runner), f"worker{index}"], env=env,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE) for index in range(4)]
        outputs = [process.communicate(timeout=30) for process in processes]
        self.assertTrue(all(process.returncode == 0 for process in processes), outputs)
        saved = json.loads((state_dir / "race.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["lines"], 4 * 12 * 25)

    def test_non_actions_and_embedded_command_text_are_ignored(self):
        script = self.root / "e2e" / "not_run.js"
        script.parent.mkdir()
        script.write_text("require('playwright');", encoding="utf-8")
        commands = (
            "python -m pytest -q test_direct_work_hook.py",
            "python -m unittest test_direct_work_hook.py",
            "python skills/util-ai-delegate/delegate.py run --engine agy",
            "python foreman.py send; python foreman.py drafts; python foreman.py track; python foreman.py brief; python foreman.py pick",
            "grep test_direct_work_hook.py notes.txt",
            "cat test_direct_work_hook.py",
            "ls test_direct_work_hook.py",
            "git diff -- test_direct_work_hook.py",
            "echo 'gh pr merge 4; node e2e/not_run.js'",
            "git commit -m 'gh pr merge 4 and node e2e/not_run.js'",
            "git status; git commit -m 'gh pr merge 4 and node e2e/not_run.js'",
            "git status; echo 'gh pr merge 4; node e2e/not_run.js'",
            "cat > note.txt <<'EOF'\ngh pr merge 4\nnode e2e/not_run.js\nEOF",
            "cat > e2e/not_run.js <<'EOF'\nrequire('playwright');\nEOF",
        )
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(hook.main(json.dumps(payload("Bash", command, self.root,
                                                              session="no-actions")), self.action_state), "")

    def test_real_stdin_process_reports_browser_and_merge_actions(self):
        script = self.root / "e2e" / "guest.js"
        script.parent.mkdir()
        script.write_text("require('playwright');", encoding="utf-8")
        wrapper = ("import sys; from pathlib import Path; sys.path.insert(0, str(Path.cwd())); "
                   "import direct_work_hook; output = direct_work_hook.main(sys.stdin.read(), "
                   f"Path(r'{self.action_state}')); sys.stdout.buffer.write((output + '\\n').encode('utf-8'))")
        outputs = []
        for command in ("node e2e/guest.js", "gh pr merge 345"):
            obj = payload("Bash", command, self.root, session="stdin-actions")
            proc = subprocess.run([sys.executable, "-c", wrapper], input=json.dumps(obj), text=True,
                                  capture_output=True, encoding="utf-8", cwd=HERE, timeout=10)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            outputs.append(json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"])
        self.assertIn("브라우저·e2e 시험", outputs[0])
        self.assertIn("delegate.py run --engine agy", outputs[0])
        self.assertIn("직접 합치기", outputs[1])
        self.assertIn("해당 작업자", outputs[1])


if __name__ == "__main__":
    unittest.main()
