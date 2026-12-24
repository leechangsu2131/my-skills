import copy
import subprocess
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

import chrome_profiles as cp
import code_run


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _make_manager(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "CONFIG", tmp_path / "config.json")
    monkeypatch.setattr(cp, "PROFILE_LINKS", tmp_path / "profile_links.json")
    monkeypatch.setattr(cp.usage_pause, "store_path", lambda: tmp_path / "pauses.json")
    browser = cp.BROWSERS[0]
    monkeypatch.setattr(cp, "load_profiles", lambda: {
        "Profile 1": {"name": "계정1", "folder": "Profile 1", "browser": browser, "sid": "acct:a@example.com"},
    })
    monkeypatch.setattr(cp, "chrome_windows", lambda: [])
    monkeypatch.setattr(cp, "browser_render_status", lambda: {})
    monkeypatch.setattr(cp.Manager, "register_hotkeys", lambda self: None)
    monkeypatch.setattr(cp.RepoStatusReader, "start", lambda self: None)
    monkeypatch.setattr(cp.Manager, "start_scan", lambda self: None)
    mgr = cp.Manager()
    mgr.scan_timer.stop()
    mgr.monitor_timer.stop()
    mgr.config_timer.stop()
    mgr.watch_timer.stop()
    mgr.code_timer.stop()
    return mgr


def test_pick_block():
    assert code_run.pick_block(None) is None
    assert code_run.pick_block([]) is None
    assert code_run.pick_block([{"lang": "python", "code": "   "}]) is None

    blocks = [
        {"lang": "bash", "code": "echo first"},
        {"lang": "python", "code": "print('last')"},
        {"lang": "text", "code": "\n  "},
    ]
    assert code_run.pick_block(blocks) == {"lang": "python", "code": "print('last')"}


def test_danger_words_safe_and_dangerous():
    assert code_run.danger_words("print('hello')\nx = '{}'.format(1)") == []
    assert code_run.danger_words("gemini --output-format text -p hi") == []

    assert "rm -rf" in code_run.danger_words("rm -rf ./build")
    assert "Remove-Item -Recurse" in code_run.danger_words("Remove-Item -Recurse -Force C:\\temp\\x")
    assert "format" in code_run.danger_words("format D: /q")
    assert "push --force" in code_run.danger_words("git push --force origin main")
    assert "push --force" in code_run.danger_words("git push -f origin main")
    assert "reg delete" in code_run.danger_words("reg delete HKCU\\Software\\Test /f")
    assert "del /s" in code_run.danger_words("del /s /q *.tmp")
    assert "rmdir /s" in code_run.danger_words("rmdir /s /q dist")
    assert "git reset --hard" in code_run.danger_words("git reset --hard HEAD~1")
    assert "git clean" in code_run.danger_words("git clean -fdx")


def test_build_prompt_includes_repo_rules_and_summary():
    repo = Path("C:/repos/HomePage")
    prompt = code_run.build_prompt("print(123)", "python", repo)
    assert "C:\\repos\\HomePage" in prompt or "C:/repos/HomePage" in prompt
    assert "python" in prompt
    assert "print(123)" in prompt
    assert "지우기" in prompt
    assert "git push" in prompt
    assert "바깥 발송" in prompt
    assert "5줄" in prompt


def test_cli_argv_default_and_custom():
    prompt = "실행해 줘\n```\necho a & echo b | x %PATH% \"q\"\n```"
    hint = code_run.STDIN_HINT
    assert code_run.cli_argv({}, prompt) == [code_run.ANTIGRAVITY]
    assert code_run.cli_argv({"code_run_cli": code_run.CLAUDE_CLI}, prompt) == [code_run.ANTIGRAVITY]   # 저장돼 있던 옛 기본값
    assert code_run.cli_argv({"code_run_cli": "claude -p --allowedTools Bash,Read"}, prompt) == [
        "claude", "-p", "--allowedTools", "Bash,Read"
    ]
    assert code_run.cli_argv({"code_run_cli": ["claude", "-p", "{prompt}", "--allowedTools", "Bash,Read"]}, prompt) == [
        "claude", "-p", hint, "--allowedTools", "Bash,Read"
    ]
    assert all(prompt not in a for a in code_run.cli_argv({}, prompt))
    assert code_run.cli_display_name(code_run.cli_argv({"code_run_cli": "gemini -y -p {prompt}"}, prompt), prompt) == "gemini -y -p"


def test_antigravity_runs_once_through_delegate_and_removes_prompt_file(tmp_path, monkeypatch):
    seen = {}

    def fake_run(argv, **kwargs):
        seen["argv"], seen["text"] = argv, Path(argv[-1]).read_text(encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="끝", stderr="")

    monkeypatch.setattr(code_run.subprocess, "run", fake_run)
    monkeypatch.setattr(code_run.sys, "executable", r"C:\Python313\pythonw.exe")
    assert code_run.run_cli([code_run.ANTIGRAVITY], tmp_path, timeout=600, input_text="지시문") == (0, "끝")
    argv = seen["argv"]
    assert argv[0].endswith("python.exe") and Path(argv[1]).is_file() and argv[2:5] == ["run", "--full", "--once"]
    assert argv[argv.index("--cd") + 1] == str(tmp_path) and argv[argv.index("--timeout") + 1] == "540"
    assert seen["text"] == "지시문" and not Path(argv[-1]).exists()


@pytest.mark.parametrize("code,out,want", [
    (0, "1. 됨\n[결과] 성공\n[util-ai-delegate] engine=agy", (True, "")),
    (0, "**[결과] 실패: 로그인 필요**", (False, "로그인 필요**")),
    (0, "[결과] 실패: 처음\n다시 돌림\n`[결과] 성공`", (True, "")),
    (0, "요약만 있음", (False, "결과 줄이 없어 됐는지 모름")),
    (1, "boom", (False, "종료 코드 1")),
    (None, "[결과] 성공", (False, "시간 초과")),
])
def test_run_outcome_reads_result_line(code, out, want):
    assert code_run.run_outcome(code, out) == want
    assert "[결과] 실패" in code_run.build_prompt("git pull")


def test_failure_record_list_and_done(tmp_path):
    info = {"why": "로그인 필요", "code_text": "python neis_x.py", "repo": "R", "label": "170", "chat_url": "https://claude.ai/chat/a",
            "cli_label": "반중력", "output": "끝", "now": datetime(2026, 12, 25, 5, 0, 0)}
    first, second = code_run.save_failure(tmp_path / "f", **info), code_run.save_failure(tmp_path / "f", **info)
    assert (first, second) == ("20261225-050000", "20261225-050000-2")
    text = code_run.list_failures(tmp_path / "f")[0].read_text(encoding="utf-8")
    assert "까닭: 로그인 필요" in text and "python neis_x.py" in text and "claude.ai/chat/a" in text
    assert code_run.mark_failure_done(tmp_path / "f", first, "고침") and not code_run.mark_failure_done(tmp_path / "f", first)
    assert [p.stem for p in code_run.list_failures(tmp_path / "f")] == [second]
    assert len(code_run.list_failures(tmp_path / "f", True)) == 2


def test_resolve_exe_finds_newest_vscode_claude(tmp_path, monkeypatch):
    monkeypatch.setattr(code_run.shutil, "which", lambda name: None)
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    for v in ("2.1.9", "2.1.350", "2.1.42"):
        exe = tmp_path / ".vscode" / "extensions" / f"anthropic.claude-code-{v}-win32-x64" / "resources" / "native-binary" / "claude.exe"
        exe.parent.mkdir(parents=True)
        exe.write_text("")
    assert "2.1.350" in code_run.resolve_exe("claude")
    assert code_run.resolve_exe("gemini") is None


def test_run_cli_mocks_subprocess_and_keeps_last_60_lines(tmp_path, monkeypatch):
    seen = {}
    lines = [f"line-{i}" for i in range(1, 85)]

    def fake_run(argv, **kwargs):
        seen["argv"] = argv
        seen["kwargs"] = kwargs
        return SimpleNamespace(returncode=0, stdout="\n".join(lines), stderr="")

    monkeypatch.setattr(code_run.subprocess, "run", fake_run)
    code, out = code_run.run_cli(["gemini", "-y", "-p", "hi"], tmp_path, timeout=123, input_text="지시문")
    assert code == 0
    assert seen["kwargs"]["input"] == "지시문"
    assert seen["argv"] == ["gemini", "-y", "-p", "hi"]
    assert seen["kwargs"]["shell"] is False
    assert seen["kwargs"]["encoding"] == "utf-8"
    assert seen["kwargs"]["timeout"] == 123
    assert seen["kwargs"]["cwd"] == str(tmp_path)
    assert seen["kwargs"]["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)
    out_lines = out.splitlines()
    assert len(out_lines) == 60
    assert out_lines[0] == "line-25"
    assert out_lines[-1] == "line-84"

    def fake_timeout(*_a, **_kw):
        raise subprocess.TimeoutExpired(cmd="gemini", timeout=5, output="part")

    monkeypatch.setattr(code_run.subprocess, "run", fake_timeout)
    t_code, t_out = code_run.run_cli(["gemini", "-y", "-p", "hi"], tmp_path, timeout=5)
    assert t_code is None
    assert "5초 넘어 멈춤" in t_out


def test_extract_uia_code_blocks_reads_last_claude_article():
    class _FakeTextRange:
        def __init__(self, text):
            self._text = text

        def GetText(self, _n):
            return self._text

    class _FakeControl:
        def __init__(self, text):
            self._text = text

        def GetTextPattern(self):
            return SimpleNamespace(DocumentRange=_FakeTextRange(self._text))

    class _FakeElement:
        def __init__(self, name="", role="", loc="", cls="", ctype=1, text="", children=None):
            self.CurrentName = name
            self.CurrentAriaRole = role
            self.CurrentLocalizedControlType = loc
            self.CurrentClassName = cls
            self.CurrentControlType = ctype
            self._text = text
            self._children = children or []

        def FindAll(self, _scope, cond):
            if cond == ("role", "article"):
                items = [c for c in self._children if c.CurrentAriaRole == "article"]
            elif cond == ("ctype", "TextControl"):
                items = [c for c in self._children if c.CurrentControlType == "TextControl"]
            else:
                items = list(self._children)
            return SimpleNamespace(Length=len(items), GetElement=lambda i, arr=items: arr[i])

    class _FakeAuto:
        class PropertyId:
            AriaRoleProperty = "role"
            ControlTypeProperty = "ctype"

        class ControlType:
            TextControl = "TextControl"
            CodeControl = "CodeControl"

        class Control:
            @staticmethod
            def CreateControlFromElement(el):
                return _FakeControl(el._text)

    class _FakeClient:
        def CreatePropertyCondition(self, prop, val):
            return (prop, val)

        def CreateTrueCondition(self):
            return ("true", True)

    old_claude = _FakeElement(role="article", children=[
        _FakeElement(name="Claude 응답: 옛 코드", ctype="TextControl"),
        _FakeElement(name="bash", role="code", ctype="GroupControl", text="echo old"),
    ])
    last_claude = _FakeElement(role="article", children=[
        _FakeElement(name="Claude 응답: 새 코드", ctype="TextControl"),
        _FakeElement(name="python", role="code", ctype="GroupControl", text="print('new')"),
    ])
    user_art = _FakeElement(role="article", children=[
        _FakeElement(name="입력 내용: 실행해 줘", ctype="TextControl"),
        _FakeElement(name="python", role="code", ctype="GroupControl", text="print('user')"),
    ])
    doc = _FakeElement(children=[old_claude, last_claude, user_art])

    blocks = code_run.extract_uia_code_blocks(doc, _FakeAuto, _FakeClient())
    assert blocks == [{"lang": "python", "code": "print('new')"}]


def test_preview_dialog_enter_esc_and_danger_double_enter(qapp, tmp_path):
    safe_dlg = code_run.make_preview_dialog(
        None, {"lang": "python", "code": "print('ok')"}, tmp_path, "gemini -y -p", []
    )
    assert safe_dlg.warn_label.isHidden()
    QTest.keyClick(safe_dlg, Qt.Key.Key_Return)
    assert safe_dlg.result() == QDialog.DialogCode.Accepted

    esc_dlg = code_run.make_preview_dialog(
        None, {"lang": "python", "code": "print('ok')"}, tmp_path, "gemini -y -p", []
    )
    QTest.keyClick(esc_dlg, Qt.Key.Key_Escape)
    assert esc_dlg.result() == QDialog.DialogCode.Rejected

    danger_dlg = code_run.make_preview_dialog(
        None, {"lang": "bash", "code": "rm -rf /tmp/x"}, tmp_path, "gemini -y -p", ["rm -rf"]
    )
    assert not danger_dlg.warn_label.isHidden()
    assert "rm -rf" in danger_dlg.warn_label.text()
    QTest.keyClick(danger_dlg, Qt.Key.Key_Return)
    assert danger_dlg.result() != QDialog.DialogCode.Accepted
    assert danger_dlg.armed is True
    QTest.keyClick(danger_dlg, Qt.Key.Key_Return)
    assert danger_dlg.result() == QDialog.DialogCode.Accepted


def test_manager_code_run_hotkey_executes_and_sends_reply(qapp, tmp_path, monkeypatch):
    assert cp.DEFAULT_HOTKEYS["code_run"] == "Ctrl+Alt+R"
    assert cp.parse_hotkey(cp.DEFAULT_HOTKEYS["code_run"]) == (0x4003, ord("R"))

    repo_dir = tmp_path / "SampleRepo"
    (repo_dir / ".git").mkdir(parents=True)

    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.cfg["groups"] = [{"name": "테스트", "profiles": ["Profile 1"]}]   # 그룹 profiles 는 프로필 키
        mgr.cfg["group_repos"] = {"테스트": str(repo_dir)}
        mgr.rebuild_tree()
        mgr.cfg["code_run_cli"] = "claude -p --allowedTools Bash,Read"

        hwnd = 4321
        mgr.windows[hwnd] = {"folder": "Profile 1", "aumid": "Chrome.UserData.Profile1", "key": "Profile 1", "chat_url": "https://claude.ai/chat/abc-123"}

        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: hwnd)
        monkeypatch.setattr(cp._user32, "GetAncestor", lambda h, _flag: h)
        monkeypatch.setattr(cp, "read_messages", lambda _h: {
            "messages": [
                {"who": "나", "text": "확인해 줘"},
                {"who": "Claude", "text": "코드입니다", "code_blocks": [
                    {"lang": "python", "code": "print(1)"},
                    {"lang": "python", "code": "print(2)"},
                ]},
            ],
            "streaming": False,
        })

        logged = []
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logged.append((title, list(lines))))

        cli_calls = []
        monkeypatch.setattr(code_run, "run_cli", lambda argv, cwd, timeout=600, input_text=None: (
            cli_calls.append((argv, cwd, input_text)) or (0, "ok-line-1\nok-line-2")
        ))

        sent = []
        monkeypatch.setattr(mgr, "reply_from_dashboard", lambda h, text, url: sent.append((h, text, url)))

        # 미리보기 창에서 Enter -> 실행 스레드 -> 결과 창에서 붙여 보내기 확인
        orig_preview = code_run.make_preview_dialog

        def auto_preview(*args, **kwargs):
            dlg = orig_preview(*args, **kwargs)
            dlg.exec = lambda: (QTest.keyClick(dlg, Qt.Key.Key_Return), dlg.result())[1]
            return dlg

        orig_result = code_run.make_result_dialog

        def auto_result(*args, **kwargs):
            dlg = orig_result(*args, **kwargs)
            monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
            dlg.exec = lambda: (dlg.send_btn.click(), dlg.result())[1]
            return dlg

        monkeypatch.setattr(code_run, "make_preview_dialog", auto_preview)
        monkeypatch.setattr(code_run, "make_result_dialog", auto_result)

        mgr.on_hotkey(cp.HOTKEY_IDS["code_run"])
        assert mgr._code_run_thread is not None
        mgr._code_run_thread.join(timeout=3)
        qapp.processEvents()

        assert len(cli_calls) == 1
        argv, cwd, stdin = cli_calls[0]
        assert argv == ["claude", "-p", "--allowedTools", "Bash,Read"]
        assert "print(2)" in stdin
        assert str(repo_dir) in stdin
        assert Path(cwd) == repo_dir

        assert len(sent) == 1
        assert sent[0][0] == hwnd
        assert sent[0][2] == "https://claude.ai/chat/abc-123"
        assert "ok-line-2" in sent[0][1]
        assert any(t == "코드 블록 실행" and "종료 0" in lines[0] for t, lines in logged)
    finally:
        mgr.close()


def test_manager_code_run_danger_requires_second_enter_and_empty_shows_popup(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        hwnd = 9876
        mgr.windows[hwnd] = {"folder": "Profile 1", "aumid": "Chrome.UserData.Profile1", "key": "Profile 1", "chat_url": "https://claude.ai/chat/xyz"}
        monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: hwnd)
        monkeypatch.setattr(cp._user32, "GetAncestor", lambda h, _flag: h)

        # 1) 코드 블록 없음 -> 말풍선 + 로그만
        popups = []
        logged = []
        monkeypatch.setattr(mgr.popup, "show_text", lambda text, sec=6: popups.append(text))
        monkeypatch.setattr(cp, "automation_log", lambda title, lines: logged.append((title, list(lines))))
        monkeypatch.setattr(cp, "read_messages", lambda _h: {
            "messages": [{"who": "Claude", "text": "그냥 설명만 있습니다."}],
            "streaming": False,
        })
        cli_calls = []
        monkeypatch.setattr(code_run, "run_cli", lambda argv, cwd, timeout=600, input_text=None: cli_calls.append(argv) or (0, "ok"))

        mgr.on_hotkey(cp.HOTKEY_IDS["code_run"])
        assert popups[-1] == "코드 블록 없음"
        assert any("코드 블록 없음" in lines[0] for _, lines in logged)
        assert cli_calls == []

        # 2) 위험 낱말 -> 첫 Enter 로는 실행 안 됨, 두 번째 Enter 로 실행됨
        monkeypatch.setattr(cp, "read_messages", lambda _h: {
            "messages": [{"who": "Claude", "text": "주의", "code_blocks": [
                {"lang": "bash", "code": "rm -rf ./tmp_dir"}
            ]}],
            "streaming": False,
        })

        orig_preview = code_run.make_preview_dialog
        first_only = {"value": True}

        def preview_with_enter_count(*args, **kwargs):
            dlg = orig_preview(*args, **kwargs)
            def fake_exec():
                QTest.keyClick(dlg, Qt.Key.Key_Return)
                if not first_only["value"]:
                    QTest.keyClick(dlg, Qt.Key.Key_Return)
                return dlg.result()
            dlg.exec = fake_exec
            return dlg

        monkeypatch.setattr(code_run, "make_preview_dialog", preview_with_enter_count)
        orig_result = code_run.make_result_dialog
        monkeypatch.setattr(code_run, "make_result_dialog",
                            lambda *a, **kw: (d := orig_result(*a, **kw), setattr(d, "exec", lambda: QDialog.DialogCode.Rejected))[0])

        mgr.on_hotkey(cp.HOTKEY_IDS["code_run"])
        assert cli_calls == []

        first_only["value"] = False
        mgr.on_hotkey(cp.HOTKEY_IDS["code_run"])
        mgr._code_run_thread.join(timeout=3)
        qapp.processEvents()
        assert len(cli_calls) == 1
        assert cli_calls[0] == [code_run.ANTIGRAVITY]
    finally:
        mgr.close()
