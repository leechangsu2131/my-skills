# Bring the shared 9222 Chrome window (profile my-skills\chrome-9222) to the front.
# Called by launch_chrome_only.bat when 9222 Chrome is already running (ISSUE-017).
# exit 0 = a window was shown, exit 1 = no window found (caller then opens a new window).
# ASCII only on purpose: Windows PowerShell 5.1 reads BOM-less files as ANSI.
$main = Get-CimInstance Win32_Process -Filter "name='chrome.exe'" |
    Where-Object { $_.CommandLine -like '*remote-debugging-port=9222*' -and $_.CommandLine -notlike '*--type=*' } |
    Select-Object -First 1
if (-not $main) { exit 1 }
Add-Type -Namespace My -Name Win -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
[DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
'@
$p = Get-Process -Id $main.ProcessId -ErrorAction SilentlyContinue
if (-not $p -or $p.MainWindowHandle -eq 0) { exit 1 }
$h = $p.MainWindowHandle
if ([My.Win]::IsIconic($h)) { [void][My.Win]::ShowWindow($h, 9) } else { [void][My.Win]::ShowWindow($h, 5) }
[void][My.Win]::SetForegroundWindow($h)
exit 0
