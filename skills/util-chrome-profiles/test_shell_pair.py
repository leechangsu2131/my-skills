"""shell_pair.py 단위 시험 (ISSUE-176 — 가짜 HTTP 서버·임시 프로필 경로만)."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

import shell_pair


class ShellPairTest(unittest.TestCase):
    def test_snippet_has_pair_p_done_and_prompt(self):
        text = shell_pair.snippet(script_path=Path("C:/work/my-skills/shell_pair.py"))
        for fn in ("function prompt", "function pair", "function p", "function done"):
            self.assertIn(fn, text)
        self.assertIn("MYSKILLS_PAIR", text)
        self.assertIn("Tee-Object", text)
        self.assertIn("Get-History -Count 1", text)
        self.assertIn("shell_pair.py", text)
        self.assertNotIn("Join-Path '\"\"'", text)
        self.assertNotIn("$PSScriptRoot", text)
        self.assertIn(shell_pair.BEGIN, text)
        self.assertIn(shell_pair.END, text)

    def test_install_twice_keeps_single_block_and_other_content(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "WindowsPowerShell" / "Microsoft.PowerShell_profile.ps1"
            p.parent.mkdir(parents=True)
            p.write_text("# user alias\nSet-Alias ll Get-ChildItem\n", encoding="utf-8")
            script = Path(d) / "shell_pair.py"
            shell_pair.install([p], script_path=script)
            shell_pair.install([p], script_path=script)
            text = p.read_text(encoding="utf-8")
            self.assertEqual(text.count(shell_pair.BEGIN), 1)
            self.assertEqual(text.count(shell_pair.END), 1)
            self.assertIn("Set-Alias ll Get-ChildItem", text)
            self.assertIn(str(script.resolve()), text)

    def test_install_updates_existing_block_and_supports_ps7_path(self):
        with tempfile.TemporaryDirectory() as d:
            ps5 = Path(d) / "WindowsPowerShell" / "Microsoft.PowerShell_profile.ps1"
            ps7 = Path(d) / "PowerShell" / "Microsoft.PowerShell_profile.ps1"
            ps5.parent.mkdir(parents=True)
            ps5.write_text(f"{shell_pair.BEGIN}\n# old\n{shell_pair.END}\n# after\n", encoding="utf-8")
            written = shell_pair.install([ps5, ps7], script_path=Path(d) / "shell_pair.py")
            self.assertEqual(written, [ps5, ps7])
            for path in (ps5, ps7):
                text = path.read_text(encoding="utf-8")
                self.assertEqual(text.count(shell_pair.BEGIN), 1)
                self.assertIn("function done", text)
            self.assertNotIn("# old", ps5.read_text(encoding="utf-8"))
            self.assertIn("# after", ps5.read_text(encoding="utf-8"))

    def test_default_profile_paths_discovers_ps5_and_ps7(self):
        ps5_profile = r"C:\Users\me\Documents\WindowsPowerShell\Microsoft.PowerShell_profile.ps1"
        ps7_profile = r"C:\Users\me\Documents\PowerShell\Microsoft.PowerShell_profile.ps1"

        def fake_which(name):
            if "pwsh" in name:
                return r"C:\Program Files\PowerShell\7\pwsh.exe"
            if "powershell" in name:
                return r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
            return None

        def fake_run(cmd, **_kwargs):
            out = ps7_profile if "pwsh" in cmd[0].lower() else ps5_profile
            return subprocess.CompletedProcess(cmd, 0, stdout=out + "\n", stderr="")

        with mock.patch("shell_pair.shutil.which", side_effect=fake_which), \
                mock.patch("shell_pair.subprocess.run", side_effect=fake_run):
            paths = shell_pair.default_profile_paths()
        self.assertEqual(paths, [Path(ps5_profile), Path(ps7_profile)])

    def test_send_posts_expected_json_to_mock_server(self):
        received = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                received["path"] = self.path
                received["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')

            def log_message(self, _fmt, *_args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as d:
                dash = Path(d) / "dashboard.json"
                dash.write_text(json.dumps({"port": port, "token": "tok123"}), encoding="utf-8")
                out = Path(d) / "out.txt"
                out.write_text("A" * 5000 + "TAIL", encoding="utf-8")
                with mock.patch.object(shell_pair, "dashboard_path", return_value=dash):
                    ok = shell_pair.send("172", "pytest -q", 2, str(out))
            self.assertTrue(ok)
            self.assertEqual(received["path"], "/api/action?t=tok123")
            body = received["body"]
            self.assertEqual(body["action"], "shell_done")
            self.assertEqual(body["profile"], "172")
            self.assertEqual(body["cmd"], "pytest -q")
            self.assertEqual(body["code"], 2)
            self.assertEqual(len(body["output"]), 4000)
            self.assertTrue(body["output"].endswith("TAIL"))
            self.assertTrue(body["cwd"])
        finally:
            server.shutdown()
            server.server_close()

    def test_send_offline_prints_message_and_returns_zero(self):
        with tempfile.TemporaryDirectory() as d:
            missing = Path(d) / "missing" / "dashboard.json"
            with mock.patch.object(shell_pair, "dashboard_path", return_value=missing), \
                    mock.patch("builtins.print") as fake_print:
                rc = shell_pair.main(["send", "--profile", "172", "--cmd", "echo x", "--code", "0"])
            self.assertEqual(rc, 0)
            fake_print.assert_called_once_with("매니저 꺼짐")

            bad_port = Path(d) / "dashboard.json"
            bad_port.write_text(json.dumps({"port": 1, "token": "tok"}), encoding="utf-8")
            with mock.patch.object(shell_pair, "dashboard_path", return_value=bad_port), \
                    mock.patch("builtins.print") as fake_print:
                ok = shell_pair.send("172", "echo x", 0)
            self.assertFalse(ok)
            fake_print.assert_called_once_with("매니저 꺼짐")


if __name__ == "__main__":
    unittest.main()
