"""단축키로 마지막 Claude 답의 코드 블록을 CLI 비대화 모드에 넘겨 실행한다 (ISSUE-121).

실패한 것은 데이터 폴더 `run-failures/` 에 남기고 Claude 가 나중에 본다(교사 12-25, ISSUE-230):
    python code_run.py failures [--all]      아직 안 본 실패(명령·위치·대화·출력)
    python code_run.py done <번호> [메모]     봤다는 표시
"""
from __future__ import annotations

import html
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

# 기본은 반중력(안티그래비티) — 맡기기 스킬이 계정을 고르고, 다 막혔으면 코덱스(교사 12-25 "대신 돌리기 정도는 반중력이", ISSUE-230).
ANTIGRAVITY = "antigravity"
DEFAULT_CLI = ANTIGRAVITY
DELEGATE = Path(__file__).resolve().parents[1] / "util-ai-delegate" / "delegate.py"
# 무엇이든 먼저 반중력이 해 보고, 안 되면 기록만 남긴다 — 기준은 개인정보가 아니라 할 수 있느냐(교사 12-25)
# Claude 로 돌릴 때(12-25 까지는 이것이 기본) — 이 PC 의 gemini CLI 는 로그인이 안 돼 인증 창을 기다리며 멈췄다(12-18 총괄 시험).
# claude 가 PATH 에 없으면 VS Code 확장의 claude.exe(가장 새 판)를 쓴다. {prompt} 는 --allowedTools 앞에(뒤면 도구 목록으로 읽힘).
CLAUDE_CLI = "claude -p {prompt} --allowedTools Bash,Read,Glob,Grep"
# 지시문(코드 포함)은 명령줄이 아니라 표준 입력으로 넘긴다 — 윈도우의 gemini·claude 는 npm .cmd 라 cmd.exe 를
# 거치는데, 여러 줄 글은 잘리고 & | % " 같은 글자는 명령으로 읽힐 수 있다(총괄 검토 12-18). 명령줄엔 영문 한 줄만.
STDIN_HINT = "Follow the instructions given on standard input."
TIMEOUT = 600
PREVIEW_LINES = 20
OUTPUT_LINES = 60

_DANGER_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("rm -rf", re.compile(r"(?<![\w-])rm\s+(?:-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r|-r\s+-f|-f\s+-r|--recursive\s+--force)\b", re.I)),
    ("Remove-Item -Recurse", re.compile(r"\bremove-item\b[^\n;|&]*-recurse\b", re.I)),
    ("format", re.compile(r"(?<![\w.-])format\s+", re.I)),
    ("push --force", re.compile(r"\bpush\b[^\n;|&]*(?:--force(?:-with-lease)?|\s-f)\b", re.I)),
    ("reg delete", re.compile(r"\breg\s+delete\b", re.I)),
    ("del /s", re.compile(r"\bdel\b[^\n;|&]*/s\b", re.I)),
    ("rmdir /s", re.compile(r"\b(?:rmdir|rd)\b[^\n;|&]*/s\b", re.I)),
    ("git reset --hard", re.compile(r"\bgit\s+reset\b[^\n;|&]*--hard\b", re.I)),
    ("git clean", re.compile(r"\bgit\s+clean\b", re.I)),
]

_FENCED_RE = re.compile(r"```([^\n`]*)\n(.*?)```", re.DOTALL)
_KNOWN_LANGS = {
    "python", "py", "powershell", "pwsh", "ps1", "bash", "sh", "zsh",
    "cmd", "bat", "javascript", "js", "typescript", "ts", "sql", "json", "yaml", "yml",
}


def pick_block(blocks: list[dict] | None) -> dict | None:
    """마지막 답의 코드 블록 목록에서 마지막 비어 있지 않은 블록({'lang', 'code'})을 고른다."""
    for item in reversed(blocks or []):
        if not isinstance(item, dict):
            continue
        code = str(item.get("code") or "").strip("\r\n")
        if not code.strip():
            continue
        lang = str(item.get("lang") or "").strip()
        return {"lang": lang, "code": code}
    return None


def extract_fenced_blocks(text: str) -> list[dict]:
    """마크다운 ``` 코드 블록이 글 안에 있을 때 [{'lang', 'code'}] 로 뽑는다."""
    out: list[dict] = []
    for m in _FENCED_RE.finditer(text or ""):
        code = m.group(2).strip("\r\n")
        if code.strip():
            out.append({"lang": m.group(1).strip(), "code": code})
    return out


_COMMAND_RE = re.compile(r"^(?:[$>]\s*|PS [^>\n]*>\s*)?(?:git|gh|glab|python3?|py|node|npm|npx|pip3?|uv|cd|powershell|pwsh|claude|codex|gemini"
                         r"|\.[\\/]\S+|\S+\.(?:bat|ps1|cmd|exe))(?=\s|$)", re.I)


def without_blocks(text: str) -> str:
    """``` 상자를 뺀 글(문장 뽑기용)."""
    return _FENCED_RE.sub("\n", text or "")


def command_blocks(text: str) -> list[str]:
    """답 글의 ``` 상자 가운데 터미널에서 돌릴 명령인 것만(주석 빼고 첫 줄이 명령으로 시작). 주소·붙일 글·코드 조각은 뺀다."""
    out = []
    for block in extract_fenced_blocks(text):
        lines = [x.strip() for x in block["code"].splitlines() if x.strip() and not x.strip().startswith("#")]
        if lines and _COMMAND_RE.match(lines[0]):
            out.append(block["code"])
    return out


def danger_words(code: str) -> list[str]:
    """실행 전 한 번 더 확인해야 하는 위험 낱말 목록."""
    text = code or ""
    found: list[str] = []
    for label, pattern in _DANGER_RULES:
        if pattern.search(text) and label not in found:
            found.append(label)
    return found


def preview_code(code: str, max_lines: int = PREVIEW_LINES) -> str:
    """미리보기 창에 띄울 위 max_lines 줄."""
    lines = (code or "").splitlines()
    if len(lines) <= max_lines:
        return "\n".join(lines)
    return "\n".join(lines[:max_lines]) + f"\n…(총 {len(lines)}줄 중 위 {max_lines}줄)"


def tail_lines(text: str, max_lines: int = OUTPUT_LINES) -> str:
    """출력 끝 max_lines 줄."""
    lines = (text or "").splitlines()
    if len(lines) <= max_lines:
        return "\n".join(lines)
    return "\n".join(lines[-max_lines:])


def build_prompt(code: str, lang: str = "", repo: Path | str | None = None) -> str:
    """CLI 비대화 모드에 넘길 한국어 지시문."""
    repo_text = str(repo) if repo else "(지정 없음)"
    lang_text = (lang or "").strip()
    fence = lang_text if lang_text else ""
    return (
        f"저장소 위치: {repo_text}\n"
        f"언어: {lang_text or '자동 판별'}\n\n"
        "이 저장소에서 아래 코드를 알맞게 실행하고 결과를 짧게 요약해 줘.\n"
        "- 경로 고치기·빠진 패키지 확인은 알아서 처리해도 됨.\n"
        "- 단, 파일·폴더 지우기, git push, 바깥 발송(메시지·메일·제출)은 하지 말 것.\n"
        "- 막히면 코드를 새로 짜거나 다른 방법으로 억지로 하지 말고, 어디서 왜 막혔는지 적고 멈춰.\n"
        "- 끝에 실행 결과를 한국어 5줄로 요약해 줘.\n"
        "- 맨 마지막 줄은 꼭 `[결과] 성공` 또는 `[결과] 실패: 까닭` 한 줄. 명령 하나라도 오류로 끝났거나 못 돌렸으면 실패.\n\n"
        f"```{fence}\n{code}\n```"
    )


def _split_cli_tokens(raw: str) -> list[str]:
    tokens = shlex.split(raw, posix=False)
    cleaned: list[str] = []
    for tok in tokens:
        if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ('"', "'"):
            tok = tok[1:-1]
        if tok:
            cleaned.append(tok)
    return cleaned


def cli_argv(cfg: dict | None, prompt: str = "") -> list[str]:
    """공유 설정 `code_run_cli` 로 CLI 인자 목록을 만든다. 예전 기본값(CLAUDE_CLI)이 저장돼 있으면 새 기본(반중력)으로 본다."""
    raw = (cfg or {}).get("code_run_cli") or DEFAULT_CLI
    if raw == CLAUDE_CLI:
        raw = DEFAULT_CLI
    if isinstance(raw, str):
        tokens = _split_cli_tokens(raw.strip() or DEFAULT_CLI)
    elif isinstance(raw, (list, tuple)):
        tokens = [str(x) for x in raw if str(x)]
    else:
        tokens = _split_cli_tokens(DEFAULT_CLI)
    if not tokens:
        tokens = _split_cli_tokens(DEFAULT_CLI)

    # {prompt} 자리에는 짧은 영문 안내만, 실제 지시문은 run_cli(input_text=prompt) 로 표준 입력에
    return [tok.replace("{prompt}", STDIN_HINT) for tok in tokens]


def cli_display_name(argv: list[str], prompt: str) -> str:
    """미리보기·로그에 표시할 CLI 명령 이름(프롬프트 본문 제외)."""
    if argv == [ANTIGRAVITY]:
        return "반중력(막히면 코덱스)"
    shown = [a for a in argv if a not in (prompt, STDIN_HINT)]
    return " ".join(shown) if shown else (argv[0] if argv else "gemini")


def resolve_exe(name: str) -> str | None:
    """실행 파일 경로 — PATH, 없고 이름이 claude 면 VS Code 확장 안 claude.exe(판 번호가 가장 큰 것)."""
    found = shutil.which(name)
    if found:
        return found
    if Path(name).stem.lower() != "claude":
        return None
    ext = Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".vscode" / "extensions"

    def version(p: Path) -> tuple:
        m = re.search(r"claude-code-(\d+(?:\.\d+)*)", str(p))
        return tuple(int(x) for x in m.group(1).split(".")) if m else ()

    exes = sorted(ext.glob("anthropic.claude-code-*/resources/native-binary/claude.exe"), key=version)
    return str(exes[-1]) if exes else None


def _run_antigravity(cwd: Path | str, timeout: int, prompt: str) -> tuple[int | None, str]:
    """맡기기 스킬로 돌린다. 명령이 필요해 --full, 오류가 나도 다른 계정이 같은 명령을 또 돌리지 않게 --once."""
    exe = Path(sys.executable)
    python = str(exe.with_name("python.exe")) if exe.name.lower() == "pythonw.exe" else str(exe)
    fd, name = tempfile.mkstemp(prefix="code-run-", suffix=".md")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(prompt)
        return run_cli([python, str(DELEGATE), "run", "--full", "--once", "--timeout", str(max(60, timeout - 60)),
                        "--cd", str(cwd), "--prompt-file", name], cwd, timeout)
    finally:
        Path(name).unlink(missing_ok=True)


def run_cli(argv: list[str], cwd: Path | str, timeout: int = TIMEOUT, input_text: str | None = None) -> tuple[int | None, str]:
    """셸 없이·창 없이 CLI 를 실행하고 (종료 코드 — 시간 초과면 None, 끝 60줄) 을 돌려준다. 지시문은 input_text(표준 입력)."""
    if argv == [ANTIGRAVITY]:
        return _run_antigravity(cwd, timeout, input_text or "")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    kwargs = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
        "cwd": str(cwd),
        "env": env,
        "shell": False,
        "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0),
        "input": input_text if input_text is not None else "",
    }
    try:
        try:
            out = subprocess.run(argv, **kwargs)
        except FileNotFoundError:
            resolved = resolve_exe(argv[0]) if argv else None
            if not resolved or resolved == argv[0]:
                raise
            out = subprocess.run([resolved, *argv[1:]], **kwargs)
    except subprocess.TimeoutExpired as exc:
        text = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        if exc.stderr and isinstance(exc.stderr, str):
            text += ("\n" if text else "") + "[stderr]\n" + exc.stderr
        text = (text + f"\n[{timeout}초 넘어 멈춤]").strip()
        return None, tail_lines(text, OUTPUT_LINES)
    except OSError as exc:
        return -1, f"[실행 못 함: {exc}]"
    text = out.stdout or ""
    if out.stderr:
        text += ("\n" if text else "") + "[stderr]\n" + out.stderr
    return out.returncode, tail_lines(text.strip(), OUTPUT_LINES)


_OUTCOME_RE = re.compile(r"^\W*\[결과\]\W*(성공|실패)[ \t]*[:：—-]?[ \t]*(.*)$", re.M)


def run_outcome(code: int | None, output: str) -> tuple[bool, str]:
    """(됐나, 안 된 까닭). 돌린 쪽이 끝값 0 으로 끝나도 명령은 실패했을 수 있어 '[결과]' 줄로 본다. 줄이 없으면 안 된 것으로 친다."""
    if code is None:
        return False, "시간 초과"
    marks = _OUTCOME_RE.findall(output or "")
    if marks and marks[-1][0] == "실패":
        return False, marks[-1][1].strip("` ") or "까닭 안 적음"
    if code != 0:
        return False, f"종료 코드 {code}"
    return (True, "") if marks else (False, "결과 줄이 없어 됐는지 모름")


def failures_dir() -> Path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_shared"))
    from skill_env import data_dir
    return data_dir("util-chrome-profiles") / "run-failures"


def save_failure(folder: Path, *, why: str, code_text: str, repo: Path | str, label: str, chat_url: str, cli_label: str,
                 output: str, now: datetime | None = None) -> str:
    """실패 한 건을 <시각>.md 로 남기고 번호를 돌려준다. 학생 정보가 들어 있을 수 있어 저장소 밖에만 둔다."""
    folder.mkdir(parents=True, exist_ok=True)
    stamp = base = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    n = 1
    while any(folder.glob(f"{stamp}.*")):
        n += 1
        stamp = f"{base}-{n}"
    (folder / f"{stamp}.md").write_text(
        f"까닭: {why}\n창: {label}\n대화: {chat_url or '(모름)'}\n위치: {repo}\n돌린 쪽: {cli_label}\n\n"
        f"■ 명령\n{code_text}\n\n■ 출력(끝부분)\n{output or '(없음)'}\n", encoding="utf-8")
    return stamp


def list_failures(folder: Path, include_done: bool = False) -> list[Path]:
    files = sorted(folder.glob("*.md"), reverse=True) if folder.is_dir() else []
    return [f for f in files if include_done or not f.name.endswith(".done.md")]


def mark_failure_done(folder: Path, stamp: str, note: str = "") -> bool:
    path = next((f for f in list_failures(folder) if f.stem == stamp), None)
    if path is None:
        return False
    with path.open("a", encoding="utf-8") as f:
        f.write(f"\n■ 봄 {datetime.now():%m-%d %H:%M} {note}\n")
    path.rename(folder / f"{stamp}.done.md")
    return True


def result_message(cli_label: str, repo: Path | str, code: int | None, output: str, limit: int = 3000) -> str:
    """대화에 붙여 보낼 결과 글."""
    body = tail_lines(output, OUTPUT_LINES).strip()
    if len(body) > limit:
        body = "…(앞부분 생략)\n" + body[-limit:]
    status = "시간 초과" if code is None else f"종료 코드 {code}"
    return f"PC 에서 실행한 결과입니다 ({status}).\nCLI: {cli_label}\n위치: {repo}\n```\n{body or '(출력 없음)'}\n```"


def _uia_element_text(el, auto) -> str:
    try:
        ctrl = auto.Control.CreateControlFromElement(el)
        txt = ctrl.GetTextPattern().DocumentRange.GetText(-1)
        if txt and txt.strip():
            return txt.strip("\r\n")
    except Exception:
        pass
    try:
        name = (el.CurrentName or "").strip("\r\n")
        if name:
            return name
    except Exception:
        pass
    return ""


def _uia_block_lang(el) -> str:
    for attr in ("CurrentName", "CurrentHelpText"):
        try:
            val = (getattr(el, attr, "") or "").strip().lower()
        except Exception:
            val = ""
        if val in _KNOWN_LANGS:
            return val
    return ""


def extract_uia_code_blocks(doc, auto, client, streaming_names: tuple[str, ...] = ()) -> list[dict]:
    """UIA DocumentControl 안 마지막 Claude article 에서 code/pre 요소를 읽는다."""
    if not doc:
        return []
    found = doc.FindAll(4, client.CreatePropertyCondition(auto.PropertyId.AriaRoleProperty, "article"))
    count = found.Length if found else 0
    if count <= 0:
        return []

    text_cond = client.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.TextControl)
    user_prefixes = ("입력 내용:", "You said:", "User:")
    target_article = None
    for idx in range(count - 1, -1, -1):
        art = found.GetElement(idx)
        try:
            name = art.CurrentName or ""
        except Exception:
            name = ""
        if name in streaming_names:
            continue
        pieces = art.FindAll(4, text_cond)
        first_text = ""
        for j in range(pieces.Length if pieces else 0):
            t = " ".join((pieces.GetElement(j).CurrentName or "").split())
            if t:
                first_text = t
                break
        if any(first_text.startswith(p) for p in user_prefixes):
            continue
        target_article = art
        break

    if not target_article:
        return []

    code_type = getattr(auto.ControlType, "CodeControl", None)
    all_nodes = target_article.FindAll(4, client.CreateTrueCondition())
    blocks: list[dict] = []
    seen_codes: list[str] = []
    for i in range(all_nodes.Length if all_nodes else 0):
        el = all_nodes.GetElement(i)
        try:
            role = (el.CurrentAriaRole or "").strip().lower()
            loc = (el.CurrentLocalizedControlType or "").strip().lower()
            cls = (el.CurrentClassName or "").strip().lower()
            ctype = el.CurrentControlType
        except Exception:
            continue
        is_code = (
            role in ("code", "pre")
            or (code_type is not None and ctype == code_type)
            or loc in ("code", "코드", "pre")
            or "code" in cls
            or "pre" in cls
        )
        if not is_code:
            continue
        code = _uia_element_text(el, auto)
        if not code.strip():
            continue
        if any(code == prev or code in prev for prev in seen_codes):
            continue
        seen_codes.append(code)
        blocks.append({"lang": _uia_block_lang(el), "code": code})
    return blocks


def make_preview_dialog(parent, block: dict, repo: Path | str, cli_label: str, dangers: list[str]):
    """실행 전 미리보기 창(Enter=실행, Esc=취소, 위험 낱말 있으면 Enter 한 번 더)."""
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

    class _CodePreviewDialog(QDialog):
        def __init__(self):
            super().__init__(parent)
            self.dangers = list(dangers)
            self.armed = not bool(self.dangers)
            self.setWindowTitle(block.get("title") or "코드 블록 실행 미리보기")
            self.resize(580, 420)
            layout = QVBoxLayout(self)

            info = QLabel(
                f"<b>언어:</b> {block.get('lang') or '(자동)'} &nbsp;&nbsp; "
                f"<b>CLI:</b> {cli_label}<br>"
                f"<b>실행 위치:</b> {repo}"
            )
            info.setTextFormat(Qt.TextFormat.RichText)
            info.setWordWrap(True)
            layout.addWidget(info)

            self.warn_label = QLabel()
            self.warn_label.setWordWrap(True)
            self.warn_label.setStyleSheet(
                "background: #3a1212; color: #ff7b7b; border: 1px solid #ff4d4f;"
                " padding: 6px 10px; font-weight: bold; border-radius: 4px;"
            )
            if self.dangers:
                self.warn_label.setText(
                    f"⚠ 위험 낱말 감지: {', '.join(self.dangers)}\n"
                    "실행하려면 Enter 를 한 번 더 누르세요 (Esc = 취소)."
                )
            else:
                self.warn_label.hide()
            layout.addWidget(self.warn_label)

            self.code_view = QPlainTextEdit()
            self.code_view.setReadOnly(True)
            self.code_view.setPlainText(preview_code(block.get("code", ""), PREVIEW_LINES))
            font = QFont("Consolas", 10)
            font.setStyleHint(QFont.StyleHint.Monospace)
            self.code_view.setFont(font)
            self.code_view.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
            self.code_view.installEventFilter(self)
            layout.addWidget(self.code_view)

            hint = QLabel("Enter = 실행 · Esc = 취소")
            hint.setStyleSheet("color: #666; font-size: 11px;")
            layout.addWidget(hint)

            btns = QHBoxLayout()
            btns.addStretch()
            self.run_btn = QPushButton("실행 (Enter)" if not self.dangers else "위험 확인 후 실행 (Enter)")
            self.run_btn.setAutoDefault(False)
            self.run_btn.setDefault(False)
            self.run_btn.clicked.connect(self._on_confirm)
            self.cancel_btn = QPushButton("취소 (Esc)")
            self.cancel_btn.setAutoDefault(False)
            self.cancel_btn.setDefault(False)
            self.cancel_btn.clicked.connect(self.reject)
            btns.addWidget(self.run_btn)
            btns.addWidget(self.cancel_btn)
            layout.addLayout(btns)
            self.setFocus()

        def _on_confirm(self):
            if self.dangers and not self.armed:
                self.armed = True
                self.warn_label.setText(
                    f"⚠ 다시 확인 ({', '.join(self.dangers)}): 지금 Enter 를 누르면 실행됩니다!"
                )
                self.run_btn.setText("정말 실행 (Enter 한 번 더)")
                return
            self.accept()

        def eventFilter(self, obj, event):
            if obj is self.code_view and event.type() == QEvent.Type.KeyPress:
                if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    self._on_confirm()
                    return True
                if event.key() == Qt.Key.Key_Escape:
                    self.reject()
                    return True
            return super().eventFilter(obj, event)

        def keyPressEvent(self, event):
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                event.accept()
                self._on_confirm()
                return
            super().keyPressEvent(event)

    return _CodePreviewDialog()


def make_result_dialog(parent, label: str, cli_label: str, repo: Path | str,
                       code: int | None, output: str, can_send: bool, failed: str = ""):
    """CLI 실행 결과 창(끝 60줄 + [대화에 붙여 보내기] 단추)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout

    class _CodeResultDialog(QDialog):
        def __init__(self):
            super().__init__(parent)
            self.send_requested = False
            self.setWindowTitle("코드 블록 실행 결과")
            self.resize(640, 460)
            layout = QVBoxLayout(self)

            status = "시간 초과" if code is None else f"종료 코드 {code}"
            if failed:
                status = f"❌ 안 됨 — {html.escape(failed)} · 기록해 두었습니다(Claude 에게 '돌리기 실패 봐줘')"
            header = QLabel(f"<b>창:</b> {label} &nbsp;&nbsp; <b>상태:</b> {status}<br><b>CLI:</b> {cli_label}<br><b>위치:</b> {repo}")
            header.setTextFormat(Qt.TextFormat.RichText)
            header.setWordWrap(True)
            layout.addWidget(header)

            self.out_view = QPlainTextEdit()
            self.out_view.setReadOnly(True)
            self.out_view.setPlainText(tail_lines(output, OUTPUT_LINES) or "(출력 없음)")
            font = QFont("Consolas", 10)
            font.setStyleHint(QFont.StyleHint.Monospace)
            self.out_view.setFont(font)
            layout.addWidget(self.out_view)

            btns = QHBoxLayout()
            btns.addStretch()
            self.send_btn = QPushButton("대화에 붙여 보내기")
            self.send_btn.setEnabled(can_send)
            if not can_send:
                self.send_btn.setToolTip("대화 주소를 확인하지 못해 붙여 보낼 수 없습니다.")
            self.send_btn.clicked.connect(self._on_send)
            self.close_btn = QPushButton("닫기")
            self.close_btn.clicked.connect(self.reject)
            btns.addWidget(self.send_btn)
            btns.addWidget(self.close_btn)
            layout.addLayout(btns)

        def _on_send(self):
            preview = tail_lines(output, 15).strip()
            ans = QMessageBox.question(
                self,
                "대화에 붙여 보내기",
                f"{label} 대화에 실행 결과를 보낼까요?\n\n{preview[:400]}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if ans == QMessageBox.StandardButton.Yes:
                self.send_requested = True
                self.accept()

    return _CodeResultDialog()


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    folder = failures_dir()
    if argv[:1] == ["done"] and len(argv) >= 2:
        ok = mark_failure_done(folder, argv[1], " ".join(argv[2:]))
        print("표시했습니다." if ok else "그 번호가 없습니다.")
        return 0 if ok else 1
    if argv[:1] != ["failures"]:
        print(__doc__)
        return 2
    items = list_failures(folder, "--all" in argv)
    for path in items:
        print(f"──── {path.stem}\n{path.read_text(encoding='utf-8')}")
    print(f"{len(items)}건")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
