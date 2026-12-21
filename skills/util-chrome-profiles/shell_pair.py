"""PowerShell 명령 창과 Chrome 프로필 매니저 연결 (ISSUE-176)."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import urllib.error
import urllib.request

BEGIN = "# >>> my-skills shell_pair >>>"
END = "# <<< my-skills shell_pair <<<"


def dashboard_path() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", "")) / "my-skills" / "util-chrome-profiles" / "dashboard.json"


def send(profile: str, cmd: str, code: int, output_file: str | None = None) -> bool:
    """매니저 현황판에 명령 완료 알림(shell_done)을 보낸다. 꺼져 있으면 안내만 하고 False 반환(종료 코드 0)."""
    try:
        info = json.loads(dashboard_path().read_text(encoding="utf-8"))
        port = int(info["port"])
        token = str(info["token"])
        if not token or port <= 0:
            raise ValueError("invalid dashboard.json")
        url = f"http://127.0.0.1:{port}/api/action?t={token}"
        output = Path(output_file).read_text(encoding="utf-8", errors="replace")[-4000:] if output_file else ""
        data = json.dumps(
            {
                "action": "shell_done",
                "profile": str(profile or ""),
                "cmd": cmd,
                "code": int(code),
                "output": output,
                "cwd": os.getcwd(),
            },
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=2) as response:
            if response.status >= 400:
                raise OSError(f"dashboard rejected request: {response.status}")
        return True
    except (OSError, ValueError, KeyError, TypeError, urllib.error.URLError):
        print("매니저 꺼짐")
        return False


def snippet(script_path: str | Path | None = None) -> str:
    """PowerShell 프로필에 넣을 shell_pair 함수 묶음을 만든다."""
    resolved = str(Path(script_path).resolve() if script_path else Path(__file__).resolve())
    escaped = resolved.replace("'", "''")
    return f"""{BEGIN}
function prompt {{
    $tag = if ($env:MYSKILLS_PAIR) {{ "[$env:MYSKILLS_PAIR] " }} else {{ "" }}
    "$tag$($executionContext.SessionState.Path.CurrentLocation)> "
}}
function pair([string]$profile) {{
    $env:MYSKILLS_PAIR = $profile
}}
function p {{
    param([Parameter(ValueFromRemainingArguments=$true)][string[]]$Command)
    $cmdText = $Command -join ' '
    if (-not $cmdText) {{ return }}
    $file = [IO.Path]::GetTempFileName()
    try {{
        $global:LASTEXITCODE = 0
        & ([scriptblock]::Create($cmdText)) 2>&1 | Tee-Object -FilePath $file
        $ok = $?
        $code = if ($null -ne $LASTEXITCODE) {{ [int]$LASTEXITCODE }} elseif ($ok) {{ 0 }} else {{ 1 }}
        python '{escaped}' send --profile "$env:MYSKILLS_PAIR" --cmd $cmdText --code $code --output-file $file
    }} finally {{
        Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue
    }}
}}
function done {{
    $h = Get-History -Count 1
    if ($h) {{
        $code = if ($null -eq $LASTEXITCODE) {{ 0 }} else {{ [int]$LASTEXITCODE }}
        python '{escaped}' send --profile "$env:MYSKILLS_PAIR" --cmd $h.CommandLine --code $code
    }}
}}
{END}
"""


def default_profile_paths() -> list[Path]:
    """Windows PowerShell 5.1 과 PowerShell 7 의 프로필($PROFILE) 경로를 찾는다."""
    found: list[Path] = []
    seen: set[str] = set()

    def add(p: Path | None) -> None:
        if not p:
            return
        key = str(p).lower()
        if key not in seen:
            seen.add(key)
            found.append(p)

    candidates = [
        shutil.which("powershell.exe") or shutil.which("powershell"),
        shutil.which("pwsh.exe") or shutil.which("pwsh"),
    ]
    ps7_default = Path(r"C:\Program Files\PowerShell\7\pwsh.exe")
    if not candidates[1] and ps7_default.exists():
        candidates[1] = str(ps7_default)

    for exe in candidates:
        if not exe:
            continue
        try:
            proc = subprocess.run(
                [exe, "-NoProfile", "-Command", "$PROFILE"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
            )
            line = (proc.stdout or "").strip().splitlines()
            if proc.returncode == 0 and line and line[-1].strip():
                add(Path(line[-1].strip()))
        except (OSError, subprocess.SubprocessError):
            pass

    docs = Path.home() / "Documents"
    ps5_fallback = docs / "WindowsPowerShell" / "Microsoft.PowerShell_profile.ps1"
    ps7_fallback = docs / "PowerShell" / "Microsoft.PowerShell_profile.ps1"
    if not any("windowspowershell" in str(p).lower() for p in found):
        add(ps5_fallback)
    if not any("windowspowershell" not in str(p).lower() and "\\powershell\\" in str(p).lower() for p in found):
        if ps7_fallback.parent.exists() or ps7_default.exists() or candidates[1]:
            add(ps7_fallback)
    return found


def install(profile_paths: list[Path] | None = None, script_path: str | Path | None = None) -> list[Path]:
    """PowerShell 프로필에 shell_pair 묶음을 넣거나 갱신한다(두 번 해도 한 묶음)."""
    paths = list(profile_paths) if profile_paths is not None else default_profile_paths()
    block = snippet(script_path=script_path)
    written: list[Path] = []
    for path in paths:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        start = old.find(BEGIN)
        if start >= 0:
            finish = old.find(END, start)
            if finish >= 0:
                old = old[:start] + old[finish + len(END):].lstrip("\r\n")
            else:
                old = old[:start]
        prefix = old.rstrip() + "\n\n" if old.strip() else ""
        path.write_text(prefix + block, encoding="utf-8")
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PowerShell 명령 창 ↔ Chrome 프로필 매니저 연결")
    sub = parser.add_subparsers(dest="action", required=True)
    s = sub.add_parser("send", help="명령 완료 알림 보내기")
    s.add_argument("--profile", default="")
    s.add_argument("--cmd", required=True)
    s.add_argument("--code", required=True, type=int)
    s.add_argument("--output-file")
    sub.add_parser("profile-snippet", help="PowerShell 프로필에 넣을 글 출력")
    sub.add_parser("install", help="PowerShell 5.1·7 프로필에 설치/갱신")
    args = parser.parse_args(argv)
    if args.action == "send":
        send(args.profile, args.cmd, args.code, args.output_file)
    elif args.action == "profile-snippet":
        print(snippet(), end="")
    else:
        for path in install():
            print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
